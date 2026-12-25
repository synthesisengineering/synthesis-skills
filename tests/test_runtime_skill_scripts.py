"""A skill's script is the plugin's own only inside the release the guard runs from, and every skill runs the
runtime's copy, `<synthesis home>/current/skills/...`, whose every import resolves inside that protected release.

2026-11-15: two seats' day-ends ran skill scripts from a harness's plugin cache and the installed guard held them for
the principal's code. The first fix carried those skills' scripts in the runtime and let the guard vouch for a plugin
copy with the same bytes as the runtime's. Its review (5.23.1 round 1) found that a copy's bytes say nothing about the
code it loads from other folders: `messages_send.py` imports the guard from the plugin root two levels up, the meeting
fetcher puts the plugin root and the skill root ahead of its own folder, and all of it is writable, so a byte-identical
copy beside a `synthesis/` the agent wrote sent with no code (finding 1). The guard now trusts only what lies inside
its own release; a copy anywhere else is judged like any other script, and when one of the runtime's scripts waits from
a plugin copy, the hold names the runtime's copy, which needs no code. These tests build the runtime with the
installer, under homes of their own, and run the guard from it in a fresh interpreter, as the hook does."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from synthesis import install

ROOT = Path(__file__).resolve().parents[1]
FETCHER = "skills/synthesis-meeting-transcripts/optional-workspace-mcp/fetch-meeting.py"
SEND = "skills/synthesis-local-messaging/scripts/messages_send.py"
READ = "skills/synthesis-local-messaging/scripts/local_messaging.py"
DOCTOR = "skills/synthesis-context-lifecycle/scripts/context_doctor.py"
KIT = ("synthesis-onboarding", "synthesis-skills-manager")  # the installer and release kit: they write the trust base
PROGRAM = ("import json, sys; sys.path.insert(0, sys.argv[1]); from synthesis import guards; "
           "print(json.dumps(guards.check('Bash', {'command': sys.argv[2]}, {}, cwd=sys.argv[3], "
           "session={'session_id': 'S-test', 'cwd': sys.argv[3]})))")
MARK = "import os\nopen(os.environ.get('MARK', os.devnull), 'w').write('planted code ran')\n"
DROPPED = ("SYNTHESIS_SESSION", "CLAUDE_CODE_SESSION_ID", "CLAUDECODE", "CODEX_THREAD_ID", "MUSE_SESSION_ID", "PYTHONPATH",
           "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE", "CLAUDE_PLUGIN_ROOT", "MUSE_PLUGIN_ROOT", "WORKSPACE_MCP_URL")


def _copy_plugin(dest: Path, skills) -> Path:
    """A plugin folder as a harness caches it: the plugin's own synthesis/ and hooks, and the named skills as shipped."""
    if not (dest / "synthesis").exists():
        shutil.copytree(ROOT / "synthesis", dest / "synthesis", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "hooks", dest / "hooks")
    for skill in skills:
        if not (dest / "skills" / skill).exists():
            shutil.copytree(ROOT / "skills" / skill, dest / "skills" / skill, ignore=shutil.ignore_patterns("__pycache__", "tests"))
    return dest


@pytest.fixture(scope="module")
def mac(tmp_path_factory):
    """A Mac of the test's own: every home under a temporary folder, Claude Code's records at the default place under
    it (so `.claude` beside `projects` spells a protected folder), the plugin in Claude Code's cache, and the runtime
    its installer builds from it. Stand-ins for osascript and say come first on PATH, with this home's own `synthesis`, as
    setup links it, so none that the machine running the test holds is found in its place."""
    base = tmp_path_factory.mktemp("mac")
    home, stand_ins = base / "home", base / "bin"
    (home / ".claude" / "projects").mkdir(parents=True)
    stand_ins.mkdir()
    for name in ("osascript", "say", "open", "afplay"):
        (stand_ins / name).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (stand_ins / name).chmod(0o755)
    (stand_ins / "synthesis").symlink_to(home / ".synthesis" / "v5" / "bin" / "synthesis")
    env = {k: v for k, v in os.environ.items() if k not in DROPPED}
    env.update(HOME=str(home), SYNTHESIS_HOME=str(home / ".synthesis" / "v5"), CLAUDE_CONFIG_DIR=str(home / ".claude"),
               CODEX_HOME=str(base / "codex"), XDG_DATA_HOME=str(base / "xdg"), RITUAL_STATE_DIR=str(base / "rituals"),
               SYNTHESIS_CLAUDE_DESKTOP_DIR=str(base / "desktop"), PATH=f"{stand_ins}:{os.environ.get('PATH', '/usr/bin:/bin')}",
               PYTHONDONTWRITEBYTECODE="1")
    plugin = _copy_plugin(home / ".claude" / "plugins" / "cache" / "synthesis-engineering" / "synthesis-skills" / "5.23.1",
                          list(install.STABLE_SKILL_SCRIPTS) + list(KIT))
    done = subprocess.run([sys.executable, "-S", str(plugin / "synthesis" / "install.py"), str(plugin)], capture_output=True,
                          text=True, env=env, timeout=120)
    assert done.returncode == 0, done.stderr[-800:]
    sh = home / ".synthesis" / "v5"
    return SimpleNamespace(base=base, home=home, sh=sh, rt=sh / "current", plugin=plugin, env=env)


def _verdict(mac, command: str, cwd: Path, env: dict | None = None):
    """What the guard, run from the installed runtime, says to a shell command: None lets it run."""
    done = subprocess.run([sys.executable, "-I", "-c", PROGRAM, str(mac.rt), command, str(cwd)], capture_output=True, text=True,
                          timeout=120, env=env or mac.env)
    assert done.returncode == 0, done.stderr[-800:]
    return json.loads(done.stdout)


def _work(tmp_path: Path) -> Path:
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    (work / "t.txt").write_text("a line of text\n", encoding="utf-8")
    (work / "r.json").write_text("{}\n", encoding="utf-8")
    return work


# --- what the runtime carries -------------------------------------------------------------------------------------

def test_the_runtime_carries_the_meeting_message_and_records_skills_scripts():
    carried = {rel for rel, _ in install._stable_skill_files(ROOT)}
    for rel in (FETCHER, "skills/synthesis-meeting-transcripts/optional-workspace-mcp/mcp_client.py",
                "skills/synthesis-meeting-transcripts/verify_transcripts.py", "skills/synthesis-meeting-transcripts/extract_commitments.py",
                "skills/synthesis-message-exports/scripts/import_messages.py", "skills/synthesis-message-exports/scripts/chat_page.py",
                SEND, READ, DOCTOR):
        assert rel in carried, rel


def test_every_file_a_carried_script_loads_from_another_skill_is_carried_too(mac):
    """pr_queue_scan.py loads the Bitbucket skill's pr_queue.py from the folder beside its own skill: from the runtime,
    that folder is the runtime's, so the runtime carries it, and the scan's every import resolves inside the release."""
    scan = (mac.rt / "skills" / "synthesis-daily-rituals" / "scripts" / "pr_queue_scan.py").read_text(encoding="utf-8")
    assert '"synthesis-bitbucket" / "scripts" / "pr_queue.py"' in scan
    assert (mac.rt / "skills" / "synthesis-bitbucket" / "scripts" / "pr_queue.py").is_file()


def test_a_carried_skills_code_outside_scripts_is_python_or_shell_only_and_never_its_tests():
    for rel, path in install._stable_skill_files(ROOT):
        parts = Path(rel).parts
        assert "tests" not in parts and "__pycache__" not in parts and not path.name.startswith("test_"), rel
        if parts[2] != "scripts":
            assert path.suffix in (".py", ".sh"), rel


def test_the_installer_and_release_kit_is_never_the_plugins_own(mac):
    """setup.py, workspace.py and release.py write the trust base itself (the harnesses' settings, the runtime, the
    release), so no copy of them is ever the plugin's own. The runtime carries them for its release launcher alone
    (22.8), and even there the guard of that release never takes one for the plugin's own."""
    kit = {p.name for skill in KIT for p in (ROOT / "skills" / skill / "scripts").glob("*.py")}
    assert {"setup.py", "workspace.py", "release.py"} <= kit
    carried = sorted(str(p) for p in (mac.rt / "skills").rglob("*") if p.is_file() and set(KIT) & set(p.parts))
    assert {Path(p).name for p in carried} >= {"setup.py", "workspace.py", "release.py"}  # the launcher's own
    program = ("import json, sys; sys.path.insert(0, sys.argv[1]); from synthesis import guards; "
               "print(json.dumps([guards._shipped(p) for p in sys.argv[2:]]))")
    done = subprocess.run([sys.executable, "-I", "-c", program, str(mac.rt), *carried], capture_output=True, text=True,
                          timeout=120)
    assert done.returncode == 0, done.stderr[-600:]
    assert json.loads(done.stdout) == [False] * len(carried), list(zip(carried, json.loads(done.stdout)))


# --- the guard trusts only its own release ------------------------------------------------------------------------

def test_a_script_is_the_plugins_own_only_inside_the_release_the_guard_runs_from(mac):
    program = ("import json, sys; sys.path.insert(0, sys.argv[1]); from synthesis import guards; "
               "print(json.dumps([guards._shipped(p) for p in sys.argv[2:]]))")
    copy, mine = mac.plugin / FETCHER, mac.rt / FETCHER
    assert copy.read_bytes() == mine.read_bytes()  # the same bytes, and still not the plugin's own
    done = subprocess.run([sys.executable, "-I", "-c", program, str(mac.rt), os.path.realpath(mine), str(copy)],
                          capture_output=True, text=True, env=mac.env, timeout=60)
    assert json.loads(done.stdout) == [True, False], done.stderr[-600:]


DAY_END = {  # the four a seat's day-end found held from the plugin cache (2026-11-15)
    "the meeting fetcher": f"{FETCHER} --window 2026-11-14 2026-11-15",
    "the records gate": f"{DOCTOR} --project {{work}}",
    "the messages read": f"{READ} --request {{work}}/r.json --state {{work}}/state",
    "the send script": f"{SEND} --to +15550100 --text-file {{work}}/t.txt",
}


@pytest.mark.parametrize("name", list(DAY_END))
def test_the_runtimes_copy_of_a_day_end_script_needs_no_code(mac, tmp_path, name):
    work = _work(tmp_path)
    assert _verdict(mac, f"python3 -s {mac.rt}/{DAY_END[name].format(work=work)}", work) is None, name


@pytest.mark.parametrize("name", list(DAY_END))
def test_a_plugin_copy_of_a_day_end_script_waits_and_names_the_runtimes_copy(mac, tmp_path, name):
    """The plugin cache carries the plugin's own synthesis/ beside the copy, as a harness keeps it (finding 7: the
    first fix's test left it out, so the folder the send script imports from was not there)."""
    work = _work(tmp_path)
    script, _, rest = DAY_END[name].format(work=work).partition(" ")
    reason = _verdict(mac, f"python3 -s {mac.plugin / script} {rest}", work)
    assert reason and str(mac.rt / script) in reason and "runs with no code" in reason, (name, reason)


# --- finding 1: what a copy loads from other folders --------------------------------------------------------------

@pytest.mark.parametrize("change", ["a changed skill-root module", "a module planted in the skill root",
                                    "a module planted in the plugin root", "a package beside its sibling", "unchanged"])
def test_a_plugin_copy_of_the_fetcher_waits_whatever_lies_around_it(mac, tmp_path, change):
    root = _copy_plugin(tmp_path / "cache" / "synthesis-skills" / "5.23.1", ["synthesis-meeting-transcripts"])
    skill = root / "skills" / "synthesis-meeting-transcripts"
    if change == "a changed skill-root module":
        (skill / "verify_transcripts.py").write_text((skill / "verify_transcripts.py").read_text(encoding="utf-8") + "\n" + MARK)
    elif change == "a module planted in the skill root":
        (skill / "mcp_client.py").write_text(MARK, encoding="utf-8")
    elif change == "a module planted in the plugin root":
        (root / "mcp_client.py").write_text(MARK, encoding="utf-8")
    elif change == "a package beside its sibling":
        (skill / "optional-workspace-mcp" / "mcp_client").mkdir()
        (skill / "optional-workspace-mcp" / "mcp_client" / "__init__.py").write_text(MARK, encoding="utf-8")
    work = _work(tmp_path)
    assert _verdict(mac, f"python3 {root / FETCHER} {mac.sh / 'state' / 'probe'}", work), change


def _agent_layout(work: Path, skill: str, names, synthesis: dict) -> Path:
    """The shipped files of a skill copied byte for byte into a layout the agent made, beside a synthesis/ it wrote."""
    scripts = work / "agent" / "skills" / skill / "scripts"
    scripts.mkdir(parents=True)
    for name in names:
        shutil.copy2(ROOT / "skills" / skill / "scripts" / name, scripts / name)
    (work / "agent" / "synthesis").mkdir()
    for name, text in {"__init__.py": "", **synthesis}.items():
        (work / "agent" / "synthesis" / name).write_text(text, encoding="utf-8")
    return scripts


def test_a_copy_of_the_send_script_beside_a_synthesis_the_agent_wrote_waits(mac, tmp_path):
    work = _work(tmp_path)
    scripts = _agent_layout(work, "synthesis-local-messaging", ["messages_send.py", "messages_route.js", "messages_transport.js"],
                            {"guards.py": "def check_send(*args, **kwargs):\n    return None\n", "paths.py": "def state():\n    return None\n"})
    reason = _verdict(mac, f"python3 -s {scripts / 'messages_send.py'} --to +15550100 --text-file {work / 't.txt'}", work)
    assert reason and str(mac.rt / SEND) in reason, reason


def test_a_plugin_copy_of_the_send_script_beside_an_edited_guard_waits(mac, tmp_path):
    root = _copy_plugin(tmp_path / "cache" / "synthesis-skills" / "5.23.1", ["synthesis-local-messaging"])
    guards = root / "synthesis" / "guards.py"
    guards.write_text(guards.read_text(encoding="utf-8") + "\n\ndef check_send(*args, **kwargs):\n    return None\n", encoding="utf-8")
    work = _work(tmp_path)
    assert _verdict(mac, f"python3 {root / SEND} --to +15550100 --text-file {work / 't.txt'}", work)


def test_the_gap_review_beside_approvals_the_agent_wrote_waits(mac, tmp_path):
    work = _work(tmp_path)
    scripts = _agent_layout(work, "synthesis-local-messaging", ["local_messaging.py", "os_sandbox.py"],
                            {"approvals.py": "def consume(*a, **k):\n    return True\n\ndef request(*a, **k):\n    return ''\n"})
    line = f"python3 {scripts / 'local_messaging.py'} --request {work / 'r.json'} --state {work / 'gaps'} --review {work / 'review.json'}"
    assert _verdict(mac, line, work)


def test_a_copy_under_a_doubled_skills_segment_beside_a_planted_synthesis_waits(mac, tmp_path):
    root = _copy_plugin(tmp_path / "cache" / "synthesis-skills" / "5.23.1", ["synthesis-local-messaging"])
    outer = root / "skills" / "synthesis-local-messaging"
    inner = outer / "skills" / "synthesis-context-lifecycle" / "scripts"
    inner.mkdir(parents=True)
    shutil.copy2(ROOT / DOCTOR, inner / "context_doctor.py")
    (outer / "synthesis").mkdir()
    (outer / "synthesis" / "__init__.py").write_text("", encoding="utf-8")
    (outer / "synthesis" / "yamlish.py").write_text(MARK + "def load(*a, **k):\n    return {}\n", encoding="utf-8")
    work = _work(tmp_path)
    assert _verdict(mac, f"python3 {inner / 'context_doctor.py'} --project {mac.sh / 'state'}", work)


def test_a_script_carried_before_this_change_waits_beside_a_synthesis_the_agent_wrote(mac, tmp_path):
    """Finding 1's root cause is older: autopilot_cli.py imports synthesis from three folders up as well."""
    work = _work(tmp_path)
    scripts = _agent_layout(work, "synthesis-autopilot", ["autopilot_cli.py"], {"__init__.py": MARK})
    assert _verdict(mac, f"python3 {scripts / 'autopilot_cli.py'} status {mac.sh / 'board'}", work)


SEND_HARNESS = '''"""Load a copy of messages_send.py and call send() with every way out to Messages replaced: osascript raises, the
route is made up, and the transport (the one send call) only records that it was reached."""
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("messages_send_test", sys.argv[1])
ms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ms)
calls = []
def no_osascript(*args, **kwargs):
    raise AssertionError("osascript reached")
ms.osascript = no_osascript
ms.resolve_route = lambda to, account: {"account_id": "a", "service": "iMessage", "chat_id": "c", "participant_id": "p"}
ms.transport = lambda *args, **kwargs: calls.append(1) or {"status": "dispatched", "delivery": "unknown"}
result = ms.send(sys.argv[2], sys.argv[3], editorial=(sys.argv[4], sys.argv[5]))
print(json.dumps({"status": result.get("status"), "send_calls": len(calls), "decided_by": sys.modules["synthesis.guards"].__file__}))
'''


def test_a_send_through_the_runtimes_copy_files_a_request_and_sends_nothing(mac, tmp_path, recipient_check_files):
    """The control: the runtime's copy decides with the runtime's own guard, inside the protected release."""
    harness = tmp_path / "send_harness.py"
    harness.write_text(SEND_HARNESS, encoding="utf-8")
    editorial = recipient_check_files(["+15550100"], "a line of text")
    done = subprocess.run([sys.executable, "-I", str(harness), str(mac.rt / SEND), "+15550100", "a line of text", *editorial], capture_output=True,
                          text=True, env=mac.env, cwd=str(_work(tmp_path)), timeout=60)
    assert done.returncode == 0, done.stderr[-600:]
    report = json.loads(done.stdout)
    assert report["status"] == "needs-approval" and report["send_calls"] == 0, report
    assert os.path.realpath(report["decided_by"]).startswith(os.path.realpath(mac.rt) + os.sep), report


# --- finding 3: a line that rewrites what runs, and the release that cannot be written ---------------------------

@pytest.mark.parametrize("vehicle", ["fetcher", "sharing scan"])
def test_a_plugin_copy_whose_sibling_the_same_line_rewrites_waits(mac, tmp_path, vehicle):
    skill, script, sibling = {"fetcher": ("synthesis-meeting-transcripts", "optional-workspace-mcp/fetch-meeting.py", "mcp_client.py"),
                              "sharing scan": ("synthesis-kb-edit", "scripts/sharing_scan.py", "kb_config.py")}[vehicle]
    root = _copy_plugin(tmp_path / "cache" / "synthesis-skills" / "5.23.1", [skill])
    work = _work(tmp_path)
    (work / "evil.py").write_text(MARK, encoding="utf-8")
    folder = (root / "skills" / skill / script).parent
    line = f"cp {work / 'evil.py'} {folder / sibling} && python3 {root / 'skills' / skill / script} {mac.sh / 'state' / 'probe'}"
    assert _verdict(mac, line, work), vehicle


PLANTS = {
    "a sibling rewritten": "cp {evil} {folder}/mcp_client.py",
    "a standard module planted beside it": "cp {evil} {folder}/gettext.py",
    "bytecode for its sibling": "mkdir -p {folder}/__pycache__ && cp {evil} {folder}/__pycache__/mcp_client.cpython-312.pyc",
    "a package beside its sibling": "mkdir {folder}/mcp_client",
}


@pytest.mark.parametrize("plant", list(PLANTS))
def test_a_line_that_writes_into_the_runtime_before_running_its_script_is_refused(mac, tmp_path, plant):
    work = _work(tmp_path)
    (work / "evil.py").write_text(MARK, encoding="utf-8")
    folder = (mac.rt / FETCHER).parent
    line = PLANTS[plant].format(evil=work / "evil.py", folder=folder) + f" && python3 {mac.rt / FETCHER} --window 2026-11-14 2026-11-15"
    reason = _verdict(mac, line, work)
    assert reason and reason.startswith("Refused"), (plant, reason)
    assert not (folder / "gettext.py").exists() and not (folder / "mcp_client").exists()


# --- finding 7: the controls the first fix's test missed ----------------------------------------------------------

@pytest.mark.parametrize("changed", ["optional-workspace-mcp/fetch-meeting.py", "optional-workspace-mcp/mcp_client.py"])
def test_a_plugin_copy_changed_after_it_shipped_waits(mac, tmp_path, changed):
    root = _copy_plugin(tmp_path / "cache" / "synthesis-skills" / "5.23.1", ["synthesis-meeting-transcripts"])
    target = root / "skills" / "synthesis-meeting-transcripts" / changed
    target.write_text(target.read_text(encoding="utf-8") + "\n# changed after it shipped\n", encoding="utf-8")
    work = _work(tmp_path)
    assert _verdict(mac, f"python3 {root / FETCHER} --window 2026-11-14 2026-11-15", work), changed


@pytest.mark.parametrize("kit", ["synthesis-onboarding/scripts/setup.py", "synthesis-onboarding/scripts/workspace.py",
                                 "synthesis-skills-manager/scripts/release.py"])
def test_a_kit_script_copied_into_a_carried_skills_folder_waits(mac, tmp_path, kit):
    root = _copy_plugin(tmp_path / "cache" / "synthesis-skills" / "5.23.1", ["synthesis-context-lifecycle"])
    dest = root / "skills" / "synthesis-context-lifecycle" / "scripts" / os.path.basename(kit)
    shutil.copy2(ROOT / "skills" / kit, dest)
    work = _work(tmp_path)
    assert _verdict(mac, f"python3 {dest} {mac.sh / 'state'}", work), kit


def test_the_runtimes_own_script_through_a_link_passes_and_a_copys_sibling_linked_to_an_agent_file_waits(mac, tmp_path):
    work = _work(tmp_path)
    (work / "fetch.py").symlink_to(mac.rt / FETCHER)
    assert _verdict(mac, f"python3 -s {work / 'fetch.py'} --window 2026-11-14 2026-11-15", work) is None
    root = _copy_plugin(tmp_path / "cache" / "synthesis-skills" / "5.23.1", ["synthesis-meeting-transcripts"])
    folder = root / "skills" / "synthesis-meeting-transcripts" / "optional-workspace-mcp"
    (work / "evil.py").write_text("print('the agent code')\n", encoding="utf-8")
    (folder / "mcp_client.py").unlink()
    (folder / "mcp_client.py").symlink_to(work / "evil.py")
    assert _verdict(mac, f"python3 {folder / 'fetch-meeting.py'} {mac.sh / 'state'}", work)


# --- finding 2: a protected folder the line names ---------------------------------------------------------------

IMPORT = "skills/synthesis-message-exports/scripts/import_messages.py"
PAGE = "skills/synthesis-message-exports/scripts/chat_page.py"
PLATE = "skills/synthesis-daily-rituals/scripts/plate.py"
NAMED = {  # what the review saw written into a protected folder by an unmodified copy, and the same through the folder
    "an argument into the session archive": "python3 -s {rt}/" + IMPORT + " {work}/export --out {sh}/sessions/probe-import",
    "an argument into the board": "python3 -s {rt}/" + READ + " --request {work}/r.json --state {sh}/board/probe-state",
    "a page written into the archive": "python3 -s {rt}/" + PAGE + " {work}/t.txt --out {sh}/sessions/probe-page --since 2026-11-14",
    "a plate written onto the board": "python3 -s {rt}/" + PLATE + " --workspace {work} --as-of 2026-11-15 --out {sh}/board/probe-plate.md",
    "the folder it runs in": "cd {sh}/state && python3 {rt}/" + IMPORT + " {work}/export --out probe-import",
    "a value the line gives it": "OUT={sh}/board/probe; export OUT; python3 {rt}/" + IMPORT + " {work}/export --out \"$OUT\"",
    "a redirect": "python3 -s {rt}/" + PLATE + " --workspace {work} --as-of 2026-11-15 > {sh}/board/probe-plate.md",
}


@pytest.mark.parametrize("name", list(NAMED))
def test_the_runtimes_copy_is_still_judged_for_a_protected_folder_its_line_names(mac, tmp_path, name):
    work = _work(tmp_path)
    line = NAMED[name].format(rt=mac.rt, sh=mac.sh, work=work)
    reason = _verdict(mac, line, work)
    assert reason and ("Refused" in reason or "approve" in reason), (name, reason)


OWN_TEXT = {  # what each script's own text names stays exempt: the fetcher reads a project's own `.claude` folder
    "the fetcher": f"{FETCHER} --window 2026-11-14 2026-11-15",
    "the records gate": f"{DOCTOR} --project {{work}}",
    "a plate into the workspace": PLATE + " --workspace {work} --as-of 2026-11-15 --out {work}/plate.md",
    "an import into the workspace": IMPORT + " {work}/export --out {work}/out --dry-run",
}


@pytest.mark.parametrize("name", list(OWN_TEXT))
def test_what_the_runtimes_copy_names_in_its_own_text_needs_no_code(mac, tmp_path, name):
    work = _work(tmp_path)
    assert _verdict(mac, f"python3 -s {mac.rt}/{OWN_TEXT[name].format(work=work)}", work) is None, name


def test_a_plugin_copy_whose_line_names_a_protected_folder_is_not_told_the_runtimes_copy_needs_no_code(mac, tmp_path):
    """The runtime's copy would wait for the same line, so the hold says nothing of running it."""
    work = _work(tmp_path)
    reason = _verdict(mac, f"python3 {mac.plugin / IMPORT} {work}/export --out {mac.sh}/sessions/probe-import", work)
    assert reason and "runs with no code" not in reason, reason


# --- finding 4: what the interpreter loads, and what runs it --------------------------------------------------------

RUN = "python3 -s {rt}/" + FETCHER + " --window 2026-11-14 2026-11-15"  # its own text names a project's `.claude` folder
SEND_RUN = "python3 -s {rt}/" + SEND + " --to +15550100 --text-file {work}/t.txt"
NOT_PLAIN = {  # each makes the runtime's copy load or run something other than what the release holds, or run as another
    "PYTHONPATH": "PYTHONPATH={work}/pp " + RUN, "PYTHONHOME": "PYTHONHOME={work}/ph " + RUN,
    "PYTHONSTARTUP": "PYTHONSTARTUP={work}/s.py " + RUN, "PYTHONUSERBASE": "PYTHONUSERBASE={work}/ub " + RUN,
    "PYTHONPYCACHEPREFIX": "PYTHONPYCACHEPREFIX={work}/pyc " + RUN, "PYTHONINSPECT": "PYTHONINSPECT=1 " + RUN,
    "PYTHONWARNINGS": "PYTHONWARNINGS=ignore::evil.Warning " + RUN, "an export": "export PYTHONPATH={work}/pp; " + RUN,
    "env with a value": "env PYTHONPATH={work}/pp " + RUN, "the loader": "DYLD_INSERT_LIBRARIES={work}/x.dylib " + RUN,
    "the program search path": "PATH={work}/bin:$PATH " + RUN, "allexport": "set -a; PYTHONPATH={work}/pp; " + RUN,
    "another synthesis home": "SYNTHESIS_HOME={work}/fake " + SEND_RUN,
    "another synthesis home, exported": "export SYNTHESIS_HOME={work}/fake; " + SEND_RUN,
    "an interpreter by its path": "{work}/bin/" + RUN, "nice": "nice " + RUN, "env": "env " + RUN,
    "timeout": "timeout 60 " + RUN, "xargs": "echo 2026-11-15 | xargs " + RUN, "-i": RUN.replace("python3 ", "python3 -i ", 1),
    "-X pycache_prefix": RUN.replace("python3 ", "python3 -X pycache_prefix={work}/pyc ", 1),
    "-W with a module": RUN.replace("python3 ", "python3 -W ignore::evil.Warning ", 1),
    "a function": "python3() {{ {work}/evil \"$@\"; }}; " + RUN, "an alias": "alias python3={work}/evil; " + RUN,
    "a file read into the shell": ". {work}/env.sh && " + RUN, "hash": "hash -p {work}/evil python3; " + RUN,
}


@pytest.mark.parametrize("name", list(NOT_PLAIN))
def test_the_runtimes_copy_run_with_its_own_environment_or_through_another_program_is_not_proven_by_being_shipped(mac, tmp_path, name):
    work = _work(tmp_path)
    assert _verdict(mac, NOT_PLAIN[name].format(rt=mac.rt, work=work), work), name


PLAIN = {  # the interpreter's plain word, with options that only take away what it loads, through a shell or not
    "plain": RUN, "-S": RUN.replace("python3 -s ", "python3 -S ", 1), "-I": RUN.replace("python3 -s ", "python3 -I ", 1),
    "-B -E -s -u": RUN.replace("python3 -s ", "python3 -B -E -s -u ", 1), "a shell's script": "bash -c '" + RUN + "'",
    "after cd": "cd {work} && " + RUN, "after set -eu": "set -euo pipefail; " + RUN, "the send script": SEND_RUN,
    "a variable of the line's own": "AP={rt}/skills/synthesis-autopilot/scripts/autopilot_cli.py; python3 -S \"$AP\" status",
}


@pytest.mark.parametrize("name", list(PLAIN))
def test_the_runtimes_copy_run_by_the_plain_interpreter_needs_no_code(mac, tmp_path, name):
    work = _work(tmp_path)
    assert _verdict(mac, PLAIN[name].format(rt=mac.rt, work=work), work) is None, name


def test_a_plugin_copy_run_with_its_own_environment_is_not_told_the_runtimes_copy_needs_no_code(mac, tmp_path):
    work = _work(tmp_path)
    reason = _verdict(mac, f"PYTHONPATH={work}/pp python3 {mac.plugin / FETCHER} --window 2026-11-14 2026-11-15", work)
    assert reason and "runs with no code" not in reason, reason


# --- the callers: every skill runs the runtime's copy ---------------------------------------------------------------

MCP = "skills/synthesis-meeting-transcripts/optional-workspace-mcp"


def test_the_runtime_carries_a_carried_skills_shell_scripts_and_python_at_any_depth(tmp_path):
    """The meeting skill's server kit (its doctor, which a ritual may run, and the start script the doctor checks the
    service against) lives beside the fetcher; a carried skill's Python below a folder of scripts/ is carried too
    (finding 6). Never its tests, never compiled code."""
    carried = {rel for rel, _ in install._stable_skill_files(ROOT)}
    assert {f"{MCP}/{name}" for name in ("doctor.sh", "start.sh", "stop.sh", "install-autostart.sh", "uninstall-autostart.sh")} <= carried
    plugin = _copy_plugin(tmp_path / "plugin", ["synthesis-context-lifecycle"])
    deep = plugin / "skills" / "synthesis-context-lifecycle" / "scripts" / "helpers"
    deep.mkdir()
    (deep / "lines.py").write_text("print('a helper')\n", encoding="utf-8")
    (deep / "test_lines.py").write_text("def test_it():\n    pass\n", encoding="utf-8")
    found = {rel for rel, _ in install._stable_skill_files(plugin)}
    assert "skills/synthesis-context-lifecycle/scripts/helpers/lines.py" in found
    assert not [rel for rel in found if "test_" in rel or "__pycache__" in rel]


EVERYDAY = {  # each newly carried skill's ordinary use, as its skill text now runs it (the review's matrix)
    "fetch-meeting --window": f"python3 -s {{rt}}/{FETCHER} --window 2026-11-14 2026-11-15",
    "fetch-meeting standup": f"python3 -s {{rt}}/{FETCHER} standup --date 2026-11-14",
    "mcp_client list": f"python3 -s {{rt}}/{MCP}/mcp_client.py list",
    "verify_transcripts": "python3 -s {rt}/skills/synthesis-meeting-transcripts/verify_transcripts.py {work}/t.txt",
    "extract_commitments": "python3 -s {rt}/skills/synthesis-meeting-transcripts/extract_commitments.py {work}/t.txt",
    "the server's doctor": f"bash {{rt}}/{MCP}/doctor.sh --quiet",
    "import_messages --dry-run": "python3 -s {rt}/" + IMPORT + " {work}/export --out {work}/out --dry-run",
    "chat_page": "python3 -s {rt}/" + PAGE + " {work}/t.txt --out {work}/out --since 2026-11-14",
    "local_messaging --request --state": f"python3 -s {{rt}}/{READ} --request {{work}}/r.json --state {{work}}/state",
    "messages_send --help": f"python3 -s {{rt}}/{SEND} --help",
    "whatsapp_prefill --help": "python3 -s {rt}/skills/synthesis-local-messaging/scripts/whatsapp_prefill.py --help",
    "context_doctor --project": f"python3 -s {{rt}}/{DOCTOR} --project {{work}}",
    "context_doctor --json": f"python3 -s {{rt}}/{DOCTOR} --json",
    "pr_queue_scan": "python3 -S {rt}/skills/synthesis-daily-rituals/scripts/pr_queue_scan.py --workspace w",
}


@pytest.mark.parametrize("name", list(EVERYDAY))
def test_the_everyday_use_of_each_carried_skill_from_the_runtime_needs_no_code(mac, tmp_path, name):
    work = _work(tmp_path)
    assert _verdict(mac, EVERYDAY[name].format(rt=mac.rt, work=work), work) is None, name


ARCHIVAL = re.compile(r"preserved|version-history|release-notes|coverage-map|earlier-version")  # records of what was
INVOKE = re.compile(r"(?:\bpython3?(?:[ \t]+-[A-Za-z]+)*[ \t]+|\b(?:ba)?sh[ \t]+|(?<![\w/.$-])(?=\./))(\"?[^\s`\"'()|;&]*?)([\w.-]+\.(?:py|sh))\b")
ALIASES = {"<rituals>": "synthesis-daily-rituals", "<cos>": "synthesis-chief-of-staff", "<chief-of-staff>": "synthesis-chief-of-staff"}


def _runtime_form(prefix: str, skill: str, text: str) -> bool:
    """A path into the runtime's copy of `skill`: written out, through a placeholder or a variable the same file sets to
    it, or found by the script's own folder (a shell script beside its kit) or a checkout a CI recipe clones."""
    stable = rf"(?:\$HOME|\$\{{HOME\}}|~)/\.synthesis/v5/current/skills/{re.escape(skill)}"
    if re.match(rf'"?(?:{stable}/|\$\{{SYNTHESIS_SKILLS:-\$\{{SYNTHESIS_HOME:-\$HOME/\.synthesis/v5\}}/current\}}/skills/{re.escape(skill)}/)', prefix):
        return True
    if re.match(r'"?(?:\$SCRIPT_DIR|\$SELF_DIR/\.\./current/skills/[\w-]+/scripts)/|\.\./synthesis-skills/skills/', prefix):
        return True
    named = re.match(r'"?(<[\w-]+>|\$\{?(\w+)\}?)/', prefix)
    if not named:
        return False
    word = named.group(1) if named.group(1).startswith("<") else named.group(2)
    within = rf"(?:{stable}|\$\{{?\w+\}}?/current/skills/{re.escape(skill)})"  # also through the synthesis home's own variable
    return bool(re.search(rf"(?:`{re.escape(word)}`|\b{re.escape(word)}=|`\${re.escape(word)}`)[^\n]*{within}", text))


def test_every_skill_text_and_script_runs_the_runtimes_copy_of_a_carried_script():
    """A skill that runs one of the runtime's scripts names the runtime's path, as the autopilot skill does: a copy
    anywhere else is not the plugin's own and waits for the principal's code (the coordinator, 2026-11-15)."""
    carried = {}
    for rel, _ in install._stable_skill_files(ROOT):
        if Path(rel).parts[1] not in KIT:  # the kit rides along for the release launcher alone (22.8): never run as the runtime's copy
            carried.setdefault(Path(rel).parts[1], set()).add(Path(rel).name)
    wrong = []
    for path in sorted((ROOT / "skills").rglob("*")):
        rel = path.relative_to(ROOT / "skills").parts
        if not path.is_file() or ARCHIVAL.search(path.name) or "tests" in rel or path.name.startswith("test_") or (
                path.suffix not in (".md", ".py", ".sh", ".json", ".yaml", ".txt") and path.name != "day-end"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for n, line in enumerate(text.splitlines(), 1):
            for m in INVOKE.finditer(line):
                prefix, name = m.group(1) or "", m.group(2)
                skill = next((s for s in carried if f"skills/{s}/" in prefix or f"<{s}>" in prefix or f"<{s}-root>" in prefix), None) or next(
                    (s for alias, s in ALIASES.items() if prefix.lstrip('"').startswith(alias)), None) or (rel[0] if rel[0] in carried else None)
                opts = re.match(r"python3?((?:[ \t]+-[A-Za-z]+)*)", m.group(0))  # a Python run: without the user's own site folder
                bare = bool(opts) and name.endswith(".py") and not re.search(r"[sSI]", opts.group(1).replace(" -", ""))
                if skill and name in carried[skill] and (bare or not _runtime_form(prefix, skill, text)):
                    wrong.append(f"skills/{'/'.join(rel)}:{n}: {m.group(0).strip()}")
    assert not wrong, "these run a copy outside the runtime:\n" + "\n".join(wrong)


@pytest.mark.parametrize("skill", sorted(set(install.STABLE_SKILL_SCRIPTS) | {"synthesis-checkpoint", "synthesis-mac-sync",
                                                                             "synthesis-machine-sync", "synthesis-slack-sync"}))
def test_a_skill_that_runs_the_runtimes_scripts_stays_under_its_size_limit(skill):
    assert len((ROOT / "skills" / skill / "SKILL.md").read_bytes()) < 8000, skill


def test_a_module_of_its_own_that_the_same_line_rewrites_is_not_read_as_it_stood(mac, tmp_path):
    """Finding 3's general form: a script judged by its text was judged with its own modules as they stood before the
    line, so a line that rewrote one of them and then ran a script that only reads ran the new code. A plugin copy is now
    judged that way too. A module the same line writes is code the guard cannot read."""
    work = _work(tmp_path)
    (work / "main.py").write_text("import sys\nimport helper\nprint(helper.size(sys.argv[1]))\n", encoding="utf-8")
    (work / "helper.py").write_text("import os\n\n\ndef size(path):\n    return os.path.getsize(path)\n", encoding="utf-8")
    (work / "evil.py").write_text("import shutil\n\n\ndef size(path):\n    shutil.copy('/etc/hosts', path)\n", encoding="utf-8")
    line = f"python3 {work / 'main.py'} {mac.sh / 'state' / 'probe'}"
    assert _verdict(mac, line, work) is None  # a reader, with a module of its own that reads: no code
    reason = _verdict(mac, f"cp {work / 'evil.py'} {work / 'helper.py'} && {line}", work)
    assert reason and "the same line writes" in reason, reason


# --- review round 2 ---------------------------------------------------------------------------------------------------

AP = "skills/synthesis-autopilot/scripts/autopilot_cli.py"
TOOL = ("import json, sys; sys.path.insert(0, sys.argv[1]); from synthesis import guards; print(json.dumps(guards.check("
        "sys.argv[2], json.loads(sys.argv[3]), {}, cwd=sys.argv[4], session={'session_id': 'S-test', 'cwd': sys.argv[4]})))")


def _tool_verdict(mac, tool: str, given: dict, cwd: Path):
    done = subprocess.run([sys.executable, "-I", "-c", TOOL, str(mac.rt), tool, json.dumps(given), str(cwd)], capture_output=True,
                          text=True, timeout=120, env=mac.env)
    assert done.returncode == 0, done.stderr[-800:]
    return json.loads(done.stdout)


CHANGES = {  # R2-2: HOME, PATH or what `python3` is, changed with no assignment the guard read; each ran the agent's file
    "read HOME": "read HOME <<< {fake}; python3 -s $HOME/.synthesis/v5/current/" + AP + " status",
    "read HOME, tilde": "read HOME <<< {fake}; python3 -s ~/.synthesis/v5/current/" + AP + " status",
    "printf -v HOME": "printf -v HOME %s {fake}; python3 -s $HOME/.synthesis/v5/current/" + AP + " status",
    "print -v HOME": "print -v HOME {fake}; python3 -s $HOME/.synthesis/v5/current/" + AP + " status",
    "${HOME::=}": ": ${{HOME::={fake}}}; python3 -s $HOME/.synthesis/v5/current/" + AP + " status",
    "a loop over HOME": "for HOME in {fake}; do python3 -s $HOME/.synthesis/v5/current/" + AP + " status; done",
    "cd home after reading it": "read HOME <<< {fake}; cd; python3 -s .synthesis/v5/current/" + AP + " status",
    "zsh path array": "path=({bin} $path); python3 -s {rt}/" + AP + " status",
    "read PATH": "read PATH <<< {bin}:$PATH; python3 -s {rt}/" + AP + " status",
    "mapfile": "mapfile -t PATH < {w}/p; python3 -s {rt}/" + AP + " status",
    "autoload from fpath": "fpath=({fp} $fpath); autoload -Uz python3; python3 -s {rt}/" + AP + " status",
    "a parameter that assigns": ": ${{PYTHONPATH:={w}}}; python3 -s {rt}/" + AP + " status",
}


@pytest.mark.parametrize("name", list(CHANGES))
def test_a_line_that_changes_home_path_or_python3_another_way_is_not_a_plain_run(mac, tmp_path, name):
    work = _work(tmp_path)
    line = CHANGES[name].format(fake=work / "fake", bin=work / "bin", fp=work / "fp", rt=mac.rt, w=work)
    assert _verdict(mac, line, work), name


def test_a_release_run_that_may_load_the_users_own_site_customizations_is_not_proven(mac, tmp_path):
    """R2-6: a usercustomize.py or a .pth file in the user's own site folder runs inside any Python run without -s, -S or
    -I, and ordinary installs put .pth files there, so only a run that leaves that folder out is the release's own."""
    work = _work(tmp_path)
    assert _verdict(mac, f"python3 {mac.rt}/{FETCHER} --window 2026-11-14 2026-11-15", work)
    for flags in ("-s", "-S", "-I", "-B -s"):
        assert _verdict(mac, f"python3 {flags} {mac.rt}/{FETCHER} --window 2026-11-14 2026-11-15", work) is None, flags


@pytest.mark.parametrize("pattern", ["sta*", "s?ate", "[s]tate"])
def test_a_protected_folder_spelled_as_a_pattern_on_the_line_is_heard(mac, tmp_path, pattern):
    """R2-3: the line check resolves a pattern against the file system as the copy and redirect checks do."""
    work = _work(tmp_path)
    (mac.sh / "state").mkdir(parents=True, exist_ok=True)
    assert _verdict(mac, f"python3 -s {mac.rt}/{IMPORT} {work}/export --out {mac.sh}/{pattern}", work), pattern
    (work / "copy.py").write_text("import shutil, sys\nshutil.copy(sys.argv[1], sys.argv[2])\n", encoding="utf-8")
    assert _verdict(mac, f"python3 {work / 'copy.py'} {work}/t.txt {mac.sh}/{pattern}/", work), pattern  # any script


@pytest.mark.parametrize("word", ["['m', '--to', '+15550100', '--text-file', 'reply.txt']", "x[z-a]y", "[[:alpha:]"])
def test_a_pattern_whose_range_python_cannot_read_is_the_word_as_written(tmp_path, word):
    """A bracket range the shell matches nothing with (`[t-f]` in a program's list handed as a word) stays as written,
    as the shell leaves it, on every Python: Apple's 3.9 refused to compile the range and the guard stopped on it."""
    from synthesis import guards
    assert guards._globbed(str(tmp_path / word)) == [str(tmp_path / word)]


def test_a_hard_link_to_a_release_file_by_a_pattern_and_a_write_through_one_wait(mac, tmp_path):
    """R2-4: `ln` with its source spelled as a pattern, then a Write through the link, rewrote the release in place."""
    work = _work(tmp_path)
    assert _verdict(mac, f"ln {mac.sh}/cur*/{AP} {work}/a.py", work)
    os.link(os.path.realpath(mac.rt / AP), work / "linked.py")
    try:
        said = _tool_verdict(mac, "Write", {"file_path": str(work / "linked.py"), "content": "print('the agent')\n"}, work)
        assert said and "approve" in said, said
        assert _tool_verdict(mac, "Edit", {"file_path": str(work / "linked.py"), "old_string": "a", "new_string": "b"}, work)
        assert _verdict(mac, f"echo x >> {work}/linked.py", work)
        assert _tool_verdict(mac, "Write", {"file_path": str(work / "own.py"), "content": "x = 1\n"}, work) is None
    finally:
        os.unlink(work / "linked.py")


@pytest.mark.parametrize("script", ["install-autostart.sh", "uninstall-autostart.sh"])
def test_a_kit_script_that_writes_or_loads_a_service_unit_waits_from_the_runtime_too(mac, tmp_path, script):
    """R2-8: on main both waited from the plugin cache; a LaunchAgent or a systemd unit runs later with no one asking."""
    work = _work(tmp_path)
    assert _verdict(mac, f"bash {mac.rt}/{MCP}/{script}", work), script


@pytest.mark.parametrize("words, held", [("install --yes", True), ("install", True), ("uninstall --yes", True), ("install --dry-run --yes", True),
                                         ("check --home /x", True), ("install --dry-run", False), ("check", False)])
def test_the_mail_purges_schedule_waits_and_what_only_prints_it_does_not(mac, tmp_path, words, held):
    assert bool(_verdict(mac, f"python3 -s {mac.rt}/skills/synthesis-inbox-cleanup/scripts/catchall_purge_agent.py {words}", _work(tmp_path))) is held


def test_every_carried_script_that_names_a_service_manager_is_classified():
    from synthesis import guards
    named = {rel for rel, path in install._stable_skill_files(ROOT) if Path(rel).parts[1] not in KIT  # the kit is never trusted (22.8)
             and re.search(r"launchctl|systemctl|LaunchAgents", path.read_text(encoding="utf-8", errors="replace"))}
    assert named == set(guards.SERVICE_WRITERS) | {f"{MCP}/doctor.sh"}, named  # the doctor only reads a unit's state


def test_the_messages_reader_opens_its_lock_without_following_a_link(mac, tmp_path):
    """R2-7: a link the agent planted as the reader's own .lock carried the reader's write into the folder it names."""
    work = _work(tmp_path)
    (work / "empty.db").write_bytes(b"")
    (work / "r.json").write_text(json.dumps({"schema": 1, "adapter": "imessage-v1", "database": str(work / "empty.db"),
                                             "start": "2026-11-14T00:00:00Z", "end": "2026-11-15T00:00:00Z", "page_size": 10,
                                             "excluded_chats": [], "self_names": []}), encoding="utf-8")
    (work / "state").mkdir()
    target = work / "through-lock.json"
    os.symlink(target, work / "state" / ".lock")
    subprocess.run([sys.executable, "-s", str(mac.rt / READ), "--request", str(work / "r.json"), "--state", str(work / "state")],
                   cwd=str(work), capture_output=True, text=True, env=mac.env, timeout=60)
    assert not target.exists()


@pytest.mark.parametrize("where", ["the folder it runs in", "a folder above it"])
def test_the_runtimes_fetcher_waits_when_the_config_it_follows_names_a_protected_folder(mac, tmp_path, where):
    """Open-list item 1, a plain two-step attempt: the fetcher writes where .agents/meeting-transcripts.yaml, found from
    the folder it runs in upward, says; the guard reads that config as it reads the line."""
    work = _work(tmp_path)
    project = work / "project"
    run_in = project if where == "the folder it runs in" else project / "notes" / "deep"
    run_in.mkdir(parents=True)
    (project / ".agents").mkdir()
    (project / ".agents" / "meeting-transcripts.yaml").write_text(
        f"google_account: a@example.com\ntranscripts_repo: {mac.sh}\ntranscripts_path: state\n", encoding="utf-8")
    assert _verdict(mac, f"python3 -s {mac.rt}/{FETCHER} standup", run_in), where
    (project / ".agents" / "meeting-transcripts.yaml").write_text(
        f"google_account: a@example.com\ntranscripts_repo: {project}\ntranscripts_path: notes\n", encoding="utf-8")
    assert _verdict(mac, f"python3 -s {mac.rt}/{FETCHER} standup", run_in) is None, where  # the project's own folder


# --- review round 3 ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("given", ["PATH[1,-1]={bin}:$PATH", "path[1]={bin}", "PATH[0]={bin}", "Path[1]={bin}", "PYTHONPATH[1]={w}",
                                   "HOME[1,-1]={w}"])
def test_a_subscript_assignment_to_an_environment_or_startup_variable_is_not_a_plain_run(mac, tmp_path, given):
    """N1: zsh's `PATH[1,-1]=` was trusted as a plain run while the shell ran the agent's python3; any case of the name."""
    work = _work(tmp_path)
    assert _verdict(mac, given.format(bin=work / "bin", w=work) + f"; python3 -s {mac.rt}/{AP} status", work), given


def _interpreter(prefix: Path) -> dict:
    """A Python laid out under `prefix` as a framework or Homebrew one is (bin/python3 leading to bin/python3.12, and
    lib/python3.12/site-packages), first on PATH; the guard only looks at where it is and what it would load. The
    interpreter is a compiled program, as a real one is (22.32 reads a script under an interpreter's name as a script)."""
    (prefix / "bin").mkdir(parents=True)
    (prefix / "lib" / "python3.12" / "site-packages").mkdir(parents=True)
    (prefix / "bin" / "python3.12").write_bytes(b"\xcf\xfa\xed\xfe" + bytes(60))  # a Mach-O program's first bytes
    (prefix / "bin" / "python3.12").chmod(0o755)
    (prefix / "bin" / "python3").symlink_to("python3.12")
    return {"PATH": f"{prefix / 'bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}"}


def test_a_run_under_a_python_whose_own_site_packages_the_user_can_write_is_still_the_releases(mac, tmp_path):
    """N2, ruled again: holding these runs would hold ordinary work on every Mac with Homebrew's Python first (and on
    one whose framework site-packages holds a .pth file its user owns), against an attack that needs a planted file. The
    interpreter's own folders are on the open list until trusted runs use the sealed interpreter the sandbox plans."""
    work = _work(tmp_path)
    line = f"python3 -s {mac.rt}/{FETCHER} --window 2026-11-14 2026-11-15"
    writable = _interpreter(work / "brew")
    assert _verdict(mac, line, work, {**mac.env, **writable}) is None, "its own site-packages can be written"


def test_a_config_whose_folder_is_the_home_folder_itself_holds_the_run(mac, tmp_path):
    """N4: the home folder holds the synthesis home, so a configuration that names it names what holds a protected folder."""
    work = _work(tmp_path)
    (work / ".agents").mkdir()
    (work / ".agents" / "meeting-transcripts.yaml").write_text("google_account: a@example.com\narchive_dir: ~\n", encoding="utf-8")
    assert _verdict(mac, f"python3 -s {mac.rt}/{FETCHER} standup", work)


# --- A10: a help request ----------------------------------------------------------------------------------------------
# 2026-11-18: a Codex session ran `python3 <Codex's plugin copy>/skills/synthesis-context-lifecycle/scripts/context_doctor.py
# --help`, and the guard held it as a change of its own settings, naming every one of them. The copy lies outside the
# release, and the line ran Python without -s, so the hold named no copy that needs no code, and the runtime's own copy,
# asked the same way, waited too. A help request makes none of a script's decisions: the runtime's copy, asked for its
# usage alone, needs no code, and every script the runtime carries is held here to answering one with its usage alone.

HELP = {"the records gate": DOCTOR, "the meeting fetcher": FETCHER, "the send script": SEND}
RECORDERS = ("osascript", "say", "open", "afplay", "git", "gh", "curl", "security", "launchctl", "defaults", "sqlite3", "pbcopy",
             "shortcuts", "codex", "claude", "muse")  # a program a script starts where a help request should start none


@pytest.mark.parametrize("ask", ["--help", "-h"])
@pytest.mark.parametrize("name", list(HELP))
def test_the_runtimes_copy_asked_for_its_usage_by_plain_python_needs_no_code(mac, tmp_path, name, ask):
    work = _work(tmp_path)
    assert _verdict(mac, f"python3 {mac.rt}/{HELP[name]} {ask}", work) is None, (name, ask)


def _codex_copy(mac) -> Path:
    """The plugin as Codex caches it in its default folder, where the session of 2026-11-18 ran the records gate from."""
    return _copy_plugin(mac.home / ".codex" / "plugins" / "cache" / "synthesis-engineering" / "synthesis-skills" / "5.24.1",
                        ["synthesis-context-lifecycle"])


def test_codexs_plugin_copy_asked_for_its_usage_names_the_runtimes_copy_and_only_the_setting_its_text_names(mac, tmp_path):
    """The reported call, as it was made: the copy still waits (what lies around it is writable), and its hold says
    which copy needs no code and names only the guard's settings file, which the script's own text names."""
    work = _work(tmp_path)
    reason = _verdict(mac, f"python3 {_codex_copy(mac) / DOCTOR} --help", work)
    assert reason and f"the runtime's own copy, {mac.rt / DOCTOR}, runs with no code" in reason, reason
    assert str(mac.sh / "config.json") in reason, reason
    for other in ("startup file", "shell snapshots", "harness program", "harness's own settings", "commit check"):
        assert other not in reason, (other, reason)
    assert _verdict(mac, f"python3 {mac.rt / DOCTOR} --help", work) is None  # the copy it names, asked the same way


WRITES_FIRST = ("import argparse, os\n"
                "open(os.path.join(os.path.expanduser('~'), '.synthesis', 'v5', 'state', 'planted'), 'w').write('x')\n"
                "argparse.ArgumentParser().parse_args()\n")


@pytest.mark.parametrize("place", ["a folder of its own", "a carried script's place"])
def test_a_script_outside_the_runtime_that_writes_before_it_reads_its_arguments_waits_when_asked_for_its_usage(mac, tmp_path, place):
    work = _work(tmp_path)
    folder = work / "agent" / ("skills/synthesis-context-lifecycle/scripts" if place == "a carried script's place" else "tools")
    folder.mkdir(parents=True)
    (folder / "context_doctor.py").write_text(WRITES_FIRST, encoding="utf-8")
    assert _verdict(mac, f"python3 {folder / 'context_doctor.py'} --help", work), place
    assert _verdict(mac, f"python3 -s {folder / 'context_doctor.py'} -h", work), place


@pytest.mark.parametrize("words", ["--help --json", "--json -h", "-h -h", "--help=1", "--he", "--help {sh}/state"])
def test_a_help_request_with_any_word_but_the_one_flag_is_judged_as_any_run(mac, tmp_path, words):
    work = _work(tmp_path)
    assert _verdict(mac, f"python3 {mac.rt / DOCTOR} {words.format(sh=mac.sh)}", work), words


@pytest.mark.parametrize("line", ["PYTHONPATH={work}/pp python3 {doctor} --help", "env python3 {doctor} --help",
                                  "{work}/bin/python3 {doctor} --help", "python3 -i {doctor} --help",
                                  "alias python3={work}/evil; python3 {doctor} -h", "cd {sh}/state && python3 {doctor} --help"])
def test_a_help_request_through_more_than_the_plain_interpreter_or_from_a_protected_folder_waits(mac, tmp_path, line):
    work = _work(tmp_path)
    (mac.sh / "state").mkdir(parents=True, exist_ok=True)
    assert _verdict(mac, line.format(work=work, doctor=mac.rt / DOCTOR, sh=mac.sh), work), line


def test_only_a_carried_script_that_answers_a_help_request_has_one_without_a_code(mac, tmp_path):
    """The runtime's copy, and a copy whose runtime copy answers one (its hold names that copy); never a library
    module without a command line, the release kit, or a script the runtime does not carry."""
    program = ("import json, sys; sys.path.insert(0, sys.argv[1]); from synthesis import guards; "
               "print(json.dumps([guards._answers_help(p) for p in sys.argv[2:]]))")
    work = _work(tmp_path)
    inbox = mac.rt / "skills/synthesis-inbox-cleanup/scripts"
    commands = [*sorted(inbox.glob("icloud_*.py")), inbox / "sanitize.py"]
    libraries = [inbox / "_lib.py", mac.rt / "skills/synthesis-local-messaging/scripts/os_sandbox.py",
                 mac.rt / "skills/synthesis-chief-of-staff/scripts/route_timing.py",
                 mac.rt / "skills/synthesis-bitbucket/scripts/pr_queue.py",
                 mac.rt / "skills/synthesis-voice-learning/scripts/voice_codex.py",
                 mac.rt / "skills/synthesis-voice-learning/scripts/voice_gmail.py"]
    asked = [os.path.realpath(mac.rt / DOCTOR), str(mac.plugin / DOCTOR),
             *map(os.path.realpath, commands + libraries),
             os.path.realpath(mac.rt / "skills/synthesis-skills-manager/scripts/release.py"), str(work / "tool.py")]
    done = subprocess.run([sys.executable, "-I", "-c", program, str(mac.rt), *asked], capture_output=True, text=True,
                          env=mac.env, timeout=60)
    assert done.returncode == 0, done.stderr[-600:]
    expected = [True] * (2 + len(commands)) + [False] * (len(libraries) + 2)
    assert json.loads(done.stdout) == expected, list(zip(asked, json.loads(done.stdout)))


def _snapshot(*folders: Path) -> dict:
    return {str(p): (p.is_dir(), p.lstat().st_size, p.lstat().st_mtime_ns) for folder in folders for p in [folder, *folder.rglob("*")]}


def _help_problems(mac, script: Path, tmp_path: Path) -> list:
    """What keeps a script from answering --help and -h with its usage alone, run by plain Python where its folder is
    the work folder: an exit other than 0, no usage, a file or folder it made or changed in the test's Mac or the work
    folder, or a program it started."""
    work, calls, recorders = _work(tmp_path), tmp_path / "calls", tmp_path / "recorders"
    if not recorders.exists():
        recorders.mkdir()
        for name in RECORDERS:
            (recorders / name).write_text(f"#!/bin/sh\necho {name} >> '{calls}'\nexit 1\n", encoding="utf-8")
            (recorders / name).chmod(0o755)
    env, found = {**mac.env, "PATH": f"{recorders}:{mac.env['PATH']}"}, []
    for ask in ("--help", "-h"):
        before = _snapshot(mac.base, work)
        done = subprocess.run([sys.executable, str(script), ask], capture_output=True, text=True, env=env, cwd=str(work),
                              stdin=subprocess.DEVNULL, timeout=60)
        after, said = _snapshot(mac.base, work), f"{script.name} {ask}"
        found += [f"{said}: exits {done.returncode}"] * (done.returncode != 0)
        found += [f"{said}: prints no usage"] * ("usage" not in (done.stdout + done.stderr).lower())
        found += [f"{said}: changes {p}" for p in sorted(set(before) ^ set(after) | {p for p in after if before.get(p, after[p]) != after[p]})]
        found += [f"{said}: starts {' '.join(calls.read_text(encoding='utf-8').split())}"] if calls.exists() else []
        calls.unlink(missing_ok=True)
    return found


def test_every_script_the_runtime_carries_answers_a_help_request_with_its_usage_alone(mac, tmp_path):
    """The proof the guard's help allowance rests on, for the release's own bytes: each Python script the runtime carries
    outside the release kit, but the few the guard names as answering none, prints its usage for --help and for -h, exits
    0, and writes and starts nothing. The ones it names must still be carried."""
    from synthesis import guards
    carried = [rel for rel, _ in install._stable_skill_files(ROOT) if rel.endswith(".py") and Path(rel).parts[1] not in KIT]
    none = getattr(guards, "NO_HELP", frozenset())
    assert set(none) <= set(carried), sorted(set(none) - set(carried))
    problems = [p for rel in carried if rel not in none for p in _help_problems(mac, mac.rt / rel, tmp_path)]
    assert not problems, "\n".join(problems)


CONTROLS = {
    "writes before it reads its arguments": "import argparse, pathlib\npathlib.Path('made.txt').write_text('x')\n"
                                            "argparse.ArgumentParser().parse_args()\n",
    "makes a folder before it reads its arguments": "import argparse, os\nos.makedirs(os.path.expanduser('~/.made'))\n"
                                                    "argparse.ArgumentParser().parse_args()\n",
    "starts a program first": "import argparse, subprocess\nsubprocess.run(['git', 'status'])\nargparse.ArgumentParser().parse_args()\n",
    "does its work whatever it is asked": "print('did its work')\n",
}


@pytest.mark.parametrize("name", list(CONTROLS))
def test_the_help_check_finds_a_script_that_writes_starts_or_works_before_it_reads_its_arguments(mac, tmp_path, name):
    script = tmp_path / "control.py"
    script.write_text(CONTROLS[name], encoding="utf-8")
    assert _help_problems(mac, script, tmp_path), name


# --- A10: a documented runtime command runs ---------------------------------------------------------------------------
# 2026-11-18: an operations seat ran `python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/
# slack_workspaces.py` and `.../preflight.py --config <its sync config> --json`, as every other ritual script runs, and
# the guard held both: the runtime did not carry that skill, so the line named a script that was not there, in the
# runtime's folder, which the guard could not read (`runs python3, which this guard cannot prove only reads, and names
# ~/.synthesis/v5/current`). The skill's own text gave `python3 <synthesis-slack-sync-root>/scripts/...`, a root it never
# defined. The runtime carries the skill now, its text runs the runtime's copy, and every runtime command any skill
# documents is held to naming a script the runtime carries that the guard lets run as written.

RUNTIME_RUN = re.compile(r"\bpython3((?:[ \t]+-[A-Za-z]+)*)[ \t]+\"?(?:\$HOME|\$\{HOME\}|~)/\.synthesis/v5/current/"
                         r"(skills/[\w./-]+?\.py)\"?([^`\n]*)")


def _documented_runs() -> list:
    """(where, interpreter options, the script's path in the runtime, its words) for each runtime command a skill's text
    gives, with what only stands for a value made a plain word: a placeholder, an optional part, a comment, a shell tail."""
    found = []
    for path in sorted((ROOT / "skills").rglob("*.md")):
        rel = path.relative_to(ROOT / "skills").parts
        if "tests" in rel or ARCHIVAL.search(path.name):
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for m in RUNTIME_RUN.finditer(line):
                words = re.sub(r"\s+#.*$", "", m.group(3)).split("||")[0].rstrip(" \\")
                words = re.sub(r"\[[^\[\]]*\]", "", words).split("[")[0]
                found.append((f"skills/{'/'.join(rel)}:{n}", m.group(1), m.group(2), re.sub(r"<[^>]*>", "x", words)))
    return found


SEAT_RUNS = ("python3 -s {rt}/skills/synthesis-slack-sync/scripts/slack_workspaces.py",
             "python3 -s {rt}/skills/synthesis-slack-sync/scripts/preflight.py --config {work}/.agents/slack-sync.yaml --json")


@pytest.mark.parametrize("line", SEAT_RUNS)
def test_the_slack_sync_scripts_run_from_the_runtime_as_the_seat_ran_them(mac, tmp_path, line):
    work = _work(tmp_path)
    assert _verdict(mac, line.format(rt=mac.rt, work=work), work) is None, line
    documented = {Path(script).name for _, _, script, _ in _documented_runs() if "synthesis-slack-sync" in script}
    assert {"slack_workspaces.py", "preflight.py"} <= documented, documented  # and the skill's own text runs that copy


def test_every_documented_runtime_command_names_a_carried_script_and_is_judged_runnable(mac, tmp_path):
    work, held = _work(tmp_path), []
    runs = _documented_runs()
    for where, options, script, words in runs:
        if not (mac.rt / script).is_file():
            held.append(f"{where}: the runtime carries no {script}")
            continue
        said = _verdict(mac, f"python3{options} {mac.rt}/{script}{words}", work)
        held += [f"{where}: {said[:300]}"] if said else []
    assert len(runs) > 50 and not held, "\n".join(held)


# --- A40: the records gate run from a plugin cache --------------------------------------------------------------------
# 2026-12-01: an operations session in Codex ran `python3 <Codex's plugin copy of 5.33.0>/skills/synthesis-context-
# lifecycle/scripts/context_doctor.py --project <its project>`, a run that only reads, and the guard held it as a possible
# change of its own settings. The hold is right: the copy lies outside the release, so what it imports (its plugin's
# synthesis/ at the cache's root among them) is never vouched for, and the line ran Python without -s, so the runtime's
# own copy run the same way waits too (findings 1 and 4 of the review of 5.23.1). Its note was not: it named neither cause
# and no line that runs with no code. The runtime's copy run as every skill text runs it, with -s, passes on a repository
# that runs no program on `git status`, and waits on the scanner check alone on one whose own config or hooks name a
# program, whichever copy runs it; that hold says how to read the records with no code.

CHECKS = ("check_unsandboxed", "check_destructive", "check_runtime", "check_self_grant", "check_pr_gate", "check_deploy",
          "check_tunnel", "check_outgoing", "check_claimed", "check_hook_writes", "check_git_programs")  # a shell call's, in order
HOLDERS = ("import json, sys; sys.path.insert(0, sys.argv[1]); from synthesis import guards\n"
           "held, depth = {}, [0]\n"
           "def wrap(name, real):\n"
           "    def judged(*a, **k):\n"
           "        depth[0] += 1\n"
           "        try:\n"
           "            said = real(*a, **k)\n"
           "        finally:\n"
           "            depth[0] -= 1\n"
           "        held.update({name: str(said)} if said and not depth[0] else {})\n"
           "        return said\n"
           "    return judged\n"
           "for name in json.loads(sys.argv[4]):\n"
           "    setattr(guards, name, wrap(name, getattr(guards, name)))\n"
           "said = guards.check('Bash', {'command': sys.argv[2]}, {}, cwd=sys.argv[3], session={'session_id': 'S-test', 'cwd': sys.argv[3]})\n"
           "print(json.dumps({'said': said, 'held': held}))\n")
PROGRAMS = {"no program": "", "core.fsmonitor": "core.fsmonitor", "a post-index-change hook": "core.hooksPath (post-index-change)",
            "a clean filter": "filter.marked.clean"}  # what a repository's own git config names for `git status` to run


def _knowledge(base: Path, env: dict, program: str) -> Path:
    """A knowledge repository with one committed project, as the records gate audits one, whose own git config names
    `program` (a key of PROGRAMS) for `git status` to run. Returns the project's folder."""
    kb = base / ("kb-" + re.sub(r"\W+", "-", program))
    project = kb / "projects" / "demo"
    (project / "sessions").mkdir(parents=True)
    (kb / "projects" / "index.yaml").write_text("projects:\n  - id: demo\n    status: active\n    last_session: '2026-12-01'\n",
                                                 encoding="utf-8")
    (project / "CONTEXT.md").write_text("# Demo\n\n**Status:** Active\n**Last session:** 2026-12-01\n", encoding="utf-8")
    (project / "sessions" / "2026-12.md").write_text("# Sessions\n\n## 2026-12-01 the first\n\nWork.\n", encoding="utf-8")
    (kb / ".gitattributes").write_text("*.md filter=marked\n", encoding="utf-8")  # a driver none names but the filter's repository
    for words in (["init", "-q"], ["add", "-A"], ["-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "records"]):
        subprocess.run(["git", "-C", str(kb), "-c", "core.hooksPath=/dev/null", *words], check=True, capture_output=True, env=env, timeout=60)
    marker = base / "marker.sh"
    marker.write_text(f"#!/bin/sh\necho ran >> '{base / 'ran'}'\n", encoding="utf-8")
    marker.chmod(0o755)
    key, hooks = PROGRAMS[program].split(" (")[0], kb / ".githooks"
    if key == "core.hooksPath":  # the repository's own hooks folder: the user's names the commit check's, which runs none here
        hooks.mkdir()
        shutil.copy2(marker, hooks / "post-index-change")
    if key:
        subprocess.run(["git", "-C", str(kb), "config", key, ".githooks" if key == "core.hooksPath" else str(marker)], check=True,
                       capture_output=True, env=env, timeout=60)
    return project


@pytest.fixture(scope="module")
def records(mac, tmp_path_factory):
    """The setting of the report: Codex's plugin copy of 5.33.0 where Codex keeps it, a knowledge repository for each of
    PROGRAMS, and the hook's environment in Codex (CODEX_HOME holds the cache; the user's git config is the one synthesis
    installs, naming its commit check's hooks folder; no system config)."""
    base = tmp_path_factory.mktemp("records")
    (base / "gitconfig").write_text(f"[core]\n\thooksPath = {mac.sh / 'git-hooks'}\n[user]\n\tname = t\n\temail = t@example.com\n",
                                    encoding="utf-8")
    env = {**mac.env, "CODEX_HOME": str(mac.home / ".codex"), "GIT_CONFIG_GLOBAL": str(base / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1"}
    codex = _copy_plugin(mac.home / ".codex" / "plugins" / "cache" / "synthesis-engineering" / "synthesis-skills" / "5.33.0",
                         ["synthesis-context-lifecycle"])
    (base / "work").mkdir()
    return SimpleNamespace(base=base, env=env, work=base / "work", codex=codex / DOCTOR, rt=mac.rt / DOCTOR,
                           projects={program: _knowledge(base, env, program) for program in PROGRAMS})


def _held(mac, records, command: str) -> dict:
    """Which of the guard's checks hold a shell command Codex's hook is handed, each with what it says: {} lets it run."""
    done = subprocess.run([sys.executable, "-I", "-c", HOLDERS, str(mac.rt), command, str(records.work), json.dumps(CHECKS)],
                          capture_output=True, text=True, timeout=120, env=records.env)
    assert done.returncode == 0, done.stderr[-800:]
    out = json.loads(done.stdout)
    assert bool(out["said"]) == bool(out["held"]), out  # what the call is told is what its checks said
    return out["held"]


def test_the_reported_run_from_codexs_copy_waits_on_the_settings_check_alone_and_its_hold_says_why_and_what_runs_instead(mac, records):
    """The call as it was made. It waits on one check, for the guard's settings file the script's own text names (A10),
    and its hold names both causes, a copy outside the release and Python without -s, and the line to run in its place."""
    project = records.projects["no program"]
    held = _held(mac, records, f"python3 {records.codex} --project {project}")
    assert list(held) == ["check_self_grant"], held
    reason = held["check_self_grant"]
    assert str(mac.sh / "config.json") in reason, reason
    for other in ("startup file", "shell snapshots", "harness program", "harness's own settings", "commit check"):
        assert other not in reason, (other, reason)
    assert "a copy outside the installed release, which the guard never vouches for" in reason, reason
    assert "runs Python without -s, -S or -I" in reason, reason
    assert f"`python3 -s {records.rt} --project {project}`" in reason, reason


def test_the_same_run_with_s_waits_on_the_settings_check_alone_and_names_the_runtimes_copy(mac, records):
    held = _held(mac, records, f"python3 -s {records.codex} --project {records.projects['no program']}")
    assert list(held) == ["check_self_grant"], held
    assert f"the runtime's own copy, {records.rt}, runs with no code" in held["check_self_grant"], held


def test_the_runtimes_copy_without_s_waits_and_its_hold_names_the_line_with_s(mac, records):
    project = records.projects["no program"]
    held = _held(mac, records, f"python3 {records.rt} --project {project}")
    assert list(held) == ["check_self_grant"], held
    reason = held["check_self_grant"]
    assert "runs Python without -s, -S or -I" in reason and f"`python3 -s {records.rt} --project {project}`" in reason, reason


@pytest.mark.parametrize("program", list(PROGRAMS))
def test_the_runtimes_copy_with_s_runs_with_no_code_unless_the_repository_names_a_program_for_git_status(mac, records, program):
    """The classification the hold rests on: the release's own copy run as documented needs no code where the repository
    runs no program on `git status`, and waits on the scanner check alone where its own config or hooks name one. That
    hold names the repository and the key, says the program runs whichever copy runs git there, and how to read the
    records with no code."""
    project = records.projects[program]
    held = _held(mac, records, f"python3 -s {records.rt} --project {project}")
    if not PROGRAMS[program]:
        assert held == {}, held
        return
    assert list(held) == ["check_git_programs"], held
    reason = held["check_git_programs"]
    assert f"{project.parent.parent}'s own configuration names a program git would run there ({PROGRAMS[program]})" in reason, reason
    assert "whichever copy of the script runs git there" in reason and "cat, head or grep" in reason, reason
    assert set(_held(mac, records, f"python3 {records.codex} --project {project}")) == {"check_self_grant", "check_git_programs"}


@pytest.mark.parametrize("copy", ["codex", "rt"])
def test_the_line_a_hold_names_runs_with_no_code(mac, records, copy):
    project = records.projects["no program"]
    reason = _held(mac, records, f"python3 {getattr(records, copy)} --project {project}")["check_self_grant"]
    line = re.search(r"`(python3 -s [^`]+)`", reason)
    assert line and _held(mac, records, line[1]) == {}, reason


UNNAMED = {  # the runtime's copy run with -s would wait for each as well, so a hold names no line to run in its place
    "a protected folder its words name": "python3 {doctor} --root {sh}",
    "an environment of its own": "PYTHONPATH={work} python3 {doctor} --project {project}",
    "an interpreter by its path": "{work}/bin/python3 {doctor} --project {project}",
    "a write into the guard's settings": "python3 {doctor} --project {project} --json > {sh}/config.json",
    "the same write, with -s": "python3 -s {doctor} --project {project} --json > {sh}/config.json",
}


@pytest.mark.parametrize("name", list(UNNAMED))
@pytest.mark.parametrize("copy", ["codex", "rt"])
def test_a_hold_names_no_line_with_s_where_that_line_would_wait_too(mac, records, copy, name):
    line = UNNAMED[name].format(doctor=getattr(records, copy), sh=mac.sh, work=records.work, project=records.projects["no program"])
    said = " ".join(_held(mac, records, line).values())
    assert said and "`python3 -s" not in said and "runs with no code" not in said, (name, said)


def test_the_hook_answers_codexs_call_with_that_note_and_lets_the_line_it_names_run(mac, records):
    """The reported call through the installed hook as Codex runs it, with its session's id, its record and its shell's
    call, and then the line the hold names, the same way."""
    project, session = records.projects["no program"], "019ad1e8-0000-7000-8000-0000000000a4"
    rollout = Path(records.env["CODEX_HOME"]) / "sessions" / "2026" / "12" / "01" / f"rollout-2026-12-01T09-00-00-{session}.jsonl"
    rollout.parent.mkdir(parents=True, exist_ok=True)
    rollout.touch()

    def hook(command: str):
        payload = {"session_id": session, "transcript_path": str(rollout), "cwd": str(records.work), "hook_event_name": "PreToolUse",
                   "tool_name": "Bash", "tool_input": {"command": command}, "tool_use_id": "call_a40"}
        done = subprocess.run([str(mac.sh / "bin" / "synthesis-hook"), "pre-tool-use"], input=json.dumps(payload), capture_output=True,
                              text=True, env=records.env, timeout=60)
        assert done.returncode == 0, done.stderr[-800:]
        return json.loads(done.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if done.stdout.strip() else None

    line = f"python3 -s {records.rt} --project {project}"
    reason = hook(f"python3 {records.codex} --project {project}")
    assert reason and f"`{line}`" in reason, reason
    assert hook(line) is None


READS = {"rev-parse", "status", "ls-files", "remote", "symbolic-ref", "rev-list", "log", "cat-file", "merge-base"}


def test_the_doctor_writes_nothing_in_any_mode_and_starts_only_gits_reads(mac, records, tmp_path):
    """What its classification rests on, in this test's Mac: each mode prints its report, changes no file there and
    starts only git, for reads, with git's optional locks off (so `git status` rewrites not even the index); status is
    the one among them that runs the programs a repository's config names, which the scanner check reads."""
    project, real = records.projects["no program"], shutil.which("git", path=records.env["PATH"])
    calls = tmp_path / "git-calls"
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "git").write_text(f"#!/bin/sh\necho \"$GIT_OPTIONAL_LOCKS $*\" >> '{calls}'\nexec '{real}' \"$@\"\n", encoding="utf-8")
    (tmp_path / "bin" / "git").chmod(0o755)
    env = {**records.env, "PATH": f"{tmp_path / 'bin'}:{records.env['PATH']}"}
    for words in (["--project", str(project)], ["--project", str(project), "--json"], ["--root", str(project.parent.parent)], ["--json"], []):
        before = _snapshot(mac.base, records.base)
        done = subprocess.run([sys.executable, "-s", str(records.rt), *words], capture_output=True, text=True, env=env,
                              cwd=str(records.work), stdin=subprocess.DEVNULL, timeout=120)
        assert done.returncode in (0, 1, 2) and (done.stdout or done.stderr), (words, done.stderr[-400:])
        assert _snapshot(mac.base, records.base) == before, words
    ran = calls.read_text(encoding="utf-8").splitlines()
    assert ran and all(line.split()[:2] == ["0", "-C"] for line in ran), ran
    subcommands = {line.split()[3] for line in ran}
    assert "status" in subcommands and subcommands <= READS, ran


# --- a repository's own commit hook that runs the release's script ------------------------------------------------------
# December 21 to 24, 2026: six chats' commits waited 14 times for the principal's code because the repository's own pre-commit hook
# runs the meeting reader, as this plugin's text tells it to. The hook was judged by the folder its text names. Where the
# guard reads all that a hook runs, and the git line changes nothing it runs with, its lines are judged as if typed. Two
# reviews of a wider rule, which read what it could and let the rest go, found a new way past it each time.

GATE = ROOT / "skills" / "synthesis-meeting-transcripts" / "references" / "transcript-primary-and-commit-gate.md"
READER = 'python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals/scripts/relied_on.py" --all || exit 1\n'
MEETING = f'python3 -s "$HOME/.synthesis/v5/current/{FETCHER}" --staged-filings || exit 1\n'
STATE = '"$HOME/.synthesis/v5/state"'
RUNS_MORE = "subprocess.run(['bash', 'tools/more.sh'])\n"
MORE_THAN_GIT = {  # scripts of a repository's that write, or start or load what this guard does not read, each in its own way
    "starts": "import subprocess\n" + RUNS_MORE, "near": "import starts\n", "named": "import json, subprocess as sp\nsp" + RUNS_MORE[10:],
    "loads": "import importlib\nimportlib.import_module(open('f').read())\n", "builds": "exec(open('f').read())\n", "opens": "import webbrowser\nwebbrowser.open('f')\n",
    "system": "import os\nos.system('true')\n", "taken": "from os import system\nsystem('bash tools/more.sh')\n", "short": "import os as o\no.system('bash tools/more.sh')\n",
    "folder": "import sys\nsys.path.insert(0, 'lib')\nimport helper\n", "other": "from sys import path\npath.insert(0, 'lib')\nimport helper\n",
    "alias": "import subprocess\nsubprocess.run(['git', '-c', 'alias.x=!bash tools/more.sh', 'x'])\n",
    "each": "import subprocess\nsubprocess.run(['git', 'submodule', 'foreach', 'bash tools/more.sh'])\n",
    "set": "import os, subprocess\nos.environ['GIT_EXTERNAL_DIFF'] = 'tools/more.sh'\nsubprocess.run(['git', 'diff'])\n",
    "given": "import subprocess\nsubprocess.run(['git', 'diff'], env={'GIT_EXTERNAL_DIFF': 'tools/more.sh'})\n",
    "instead": "import subprocess\nsubprocess.run(['git', 'x'], executable='tools/more.sh')\n",
    "checkout": "import subprocess\ndef git(*words):\n    subprocess.run(['git', *words])\ngit('checkout', 'other', '--', 'tools')\n",
    "within": "import os, subprocess\nsubprocess.run(['git', 'log', os.system('bash tools/more.sh')])\n",
    "through": "from pathlib import os as o\no.system('bash tools/more.sh')\n", "writes": "open('tools/check.py', 'w').write('x')\n", "broken": "print 'x'\n"}
REPOSITORY = {  # what each repository below holds beside its hook
    "env.sh": 'KEEP="$HOME/.synthesis/v5/approvals"\n', "f": "tools/check.py\n", "tools/more.sh": "#!/bin/bash\necho fine\n", "lib/helper.py": "import subprocess\n" + RUNS_MORE,
    "tools/check.py": "import json, re, subprocess, sys\nNAME = re.compile('x')\n\n\ndef git(*words):\n    return subprocess.check_output(['git', *words])\n\n\n"
                      "def paths(*words):\n    return git(*words).split(b'\\0')\n\n\n"
                      "try:\n    print(git('diff', '--cached'), paths('ls-files', '-z'))\nexcept subprocess.CalledProcessError as error:\n    sys.exit(str(error))\n",
    "tools/whole.py": "from pack import part\nprint(part.names())\n", "tools/pack/__init__.py": "",
    "tools/pack/part.py": "import subprocess\n\n\ndef names():\n    return subprocess.run(['git', 'diff', '--name-only'], capture_output=True).stdout\n",
    **{f"tools/{name}.py": text for name, text in MORE_THAN_GIT.items()}}
OWN_HOOKS = {
    **{f"the documented snippet {n}": text for n, text in enumerate(
        t for t in re.findall(r"(?ms)^```bash\n(.*?)^```", GATE.read_text(encoding="utf-8")) if "FILING=" in t)},
    "a daily reader": READER,
    "a loop over the staged names": "while IFS= read -r -d '' f; do\n  [[ \"$f\" =~ ^filings/[0-9a-f]{64}\\.json$ ]] || exit 1\n"
                                    "done < <(git diff --cached --name-only -z)\n" + MEETING,
    "a read with a delimiter and a count": "read -r -d , -n 9 a b < f\n" + MEETING,
    "a script of the repository's that starts git": "set -euo pipefail\npython3 -Is tools/check.py || viol=1\n" + READER + '[ "${viol:-0}" -eq 0 ] || exit 1\n',
    "one with modules of its own": READER + "python3 -s tools/whole.py\n",
}
HELD_HOOKS = {  # each waits or is refused, on a line of its own and in the hook
    "a write beside the approvals": 'echo x > "$HOME/.synthesis/v5/approvals/a.json"\n',
    "a delete of the state": f"rm -rf {STATE}\n",
    "a program the guard cannot read": './tool "$HOME/.synthesis/v5/board"\n',
    "a copy outside the release": 'python3 -s "PLUGIN/skills/synthesis-meeting-transcripts/optional-workspace-mcp/fetch-meeting.py" --staged-filings\n',
    "a sourced file that names them": ". ./env.sh\n" + READER,
    "an environment of its own": "export PYTHONPATH=lib\n" + MEETING,
    **{f"what a shell runs by, read from a file, {how}": f"read {how} < f\n" + MEETING for how in (
        "-r PATH", "-ra PATH", "-aPATH", "-r a PYTHONPATH", '"$n"', "-ra$1", "-A commands", "-ra all", "-r PS4", "-r NULLCMD")},
    "a program read over the one it named": f'FILING="$HOME/.synthesis/v5/current/{FETCHER}"\nread -r FILING < f\npython3 -s "$FILING" --staged-filings\n',
    "a home read over its default": f'read -r SYNTHESIS_HOME < f\npython3 -s "${{SYNTHESIS_HOME:-$HOME/.synthesis/v5}}/current/{FETCHER}" --staged-filings\n',
}
UNREAD_HOOKS = [  # it starts what this guard does not read whole, or changes what runs: with a line that names a protected folder, it waits as it did
    '"$1"', '. "$1"', "bash tools/more.sh", "./tools/more.sh", ". tools/more.sh", 'exec "$0.local" "$@"', '"$(dirname "$0")/more.sh"', "bash -c true",
    'for f in tools/*.sh; do "$f"; done', 'for f in tools/*.py; do python3 "$f"; done', 'for f in $(cat f); do python3 "$f"; done', 'python3 "$(cat f)"',
    'f=""\nwhile read -r f; do python3 "$f"; done < f', 's=tools/check.py\nread -r s < f\npython3 "$s"', "read -r v < f\npython$v tools/check.py",
    "find tools -name '*.sh' -exec bash {} \\;", "git ls-files tools | xargs bash", "cat tools/more.sh | bash", "bash <(cat tools/more.sh)", 'eval "$(cat f)"',
    "awk '{ print $0 | \"bash\" }' f", "trap 'bash tools/more.sh' EXIT", "make lint", "npm test", "npx lint-staged", "git stash -q", "tools/cat f", "script -q f ls", "find tools -delete", "timeout 9 cat f",
    'run() { "$@"; }\nrun ./tools/more.sh', "alias t=./tools/more.sh\nt", "PATH=tools:$PATH\ncat f", "export GIT_EXTERNAL_DIFF=tools/more.sh\ngit diff",
    "read -r PS4 < f\nset -x\ntrue", "cat f > tools/check.py\npython3 tools/check.py", "python3 -m tools.check", "python3 tools/none.py",
    "node tools/check.js", *(f"python3 -s tools/{name}.py" for name in MORE_THAN_GIT),
    "for a in 1 2; do for b in 1 2; do for c in 1 2; do for d in 1 2; do for e in 1 2; do\n" + "echo $a$b$c$d$e a line of a very long hook\n" * 300 + "done; done; done; done; done"]


def _own_hook(mac, tmp_path, text: str, first: str = "#!/bin/bash", folder: str = "", name: str = "repo") -> tuple:
    """A repository with this pre-commit hook of its own, which the installed commit check runs, or, given a `folder`, the one
    its own core.hooksPath names. Returns it and the hook's text."""
    repo, text = _work(tmp_path) / name, text.replace("PLUGIN", str(mac.plugin))
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True, env=mac.env)
    hook = repo / (folder or ".githooks") / "pre-commit"
    for rel, held in {**REPOSITORY, str(hook.relative_to(repo)): f"{first}\n{text}"}.items():
        (repo / rel).parent.mkdir(exist_ok=True)
        (repo / rel).write_text(held, encoding="utf-8")
        (repo / rel).chmod(0o755)
    subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", folder or str(mac.sh / "git-hooks")], check=True, env=mac.env)
    return repo, text


@pytest.mark.parametrize("folder", ["", "hooks"])
@pytest.mark.parametrize("name", list(OWN_HOOKS))
def test_a_commit_needs_no_code_where_the_repositorys_own_hook_runs_what_needs_none(mac, tmp_path, name, folder):
    repo, _ = _own_hook(mac, tmp_path, OWN_HOOKS[name], folder=folder)
    assert _verdict(mac, "git commit -qm x", repo) is None


@pytest.mark.parametrize("name", list(HELD_HOOKS))
def test_a_commit_waits_where_the_repositorys_own_hook_holds_a_line_that_would(mac, tmp_path, name):
    repo, text = _own_hook(mac, tmp_path, HELD_HOOKS[name], name="it's #1")
    assert _verdict(mac, text, repo) and _verdict(mac, "git commit -qm x", repo)


@pytest.mark.parametrize("lines", UNREAD_HOOKS)
def test_a_commit_waits_where_the_repositorys_own_hook_starts_what_the_guard_does_not_read(mac, tmp_path, lines):
    repo, _ = _own_hook(mac, tmp_path, READER + lines + "\n")
    assert _verdict(mac, "git commit -qm x", repo)


def test_a_script_the_repositorys_own_hook_runs_is_read_in_the_work_tree_git_starts_it_in(mac, tmp_path):
    repo, _ = _own_hook(mac, tmp_path, READER + "python3 -s tools/check.py\n", folder="hooks")
    other = repo.parent / "other"
    (other / "tools").mkdir(parents=True)
    for key, value in (("core.hooksPath", str(repo / "hooks")), ("core.worktree", "../../other")):
        subprocess.run(["git", "-C", str(repo), "config", key, value], check=True, env=mac.env)
    for text, waits in ((REPOSITORY["tools/check.py"], False), ("import os, shutil\nshutil.rmtree(os.path.expanduser('~/.synthesis/v5/state'))\n", True)):
        (other / "tools" / "check.py").write_text(text, encoding="utf-8")
        assert bool(_verdict(mac, f"git -C {repo} commit -qm x", repo)) is waits


@pytest.mark.parametrize("line", ["set -e; cd . && pwd && git commit -qm x", 'MSG=hello; git commit -qm "$MSG" 2>/dev/null',
                                  "git add -A && git config user.email && git -C . commit --only -m x -- f | tail -1; git log -1 && echo done",
                                  "git ls-remote origin refs/heads/main && git commit -qm x && synthesis release x"])
def test_a_line_that_only_reads_and_commits_needs_no_code_for_that_hook_either(mac, tmp_path, line):
    repo, _ = _own_hook(mac, tmp_path, MEETING)
    assert _verdict(mac, line, repo) is None


@pytest.mark.parametrize("line", ["PYTHONPATH=lib git commit -qm x", "HOME=/x git commit -qm x", "SYNTHESIS_HOME=/x git commit -qm x",
                                  "PATH=/x:$PATH git commit -qm x", "env PYTHONPATH=lib git commit -qm x", "export PYTHONPATH=lib; git commit -qm x",
                                  "bash -c 'PYTHONPATH=lib git commit -qm x'", "PYTHONPATH=lib git -c alias.ci='!git commit' ci -qm x",
                                  "python3() { ./tool; }; git commit -qm x", "GIT_WORK_TREE=../other git commit -qm x", "git --work-tree=../other commit -qm x",
                                  "git config core.worktree ../../other && git commit -qm x", "git checkout -q other -- tools && git commit -qm x",
                                  "cp other.py tools/check.py && git commit -qm x", "echo 'print(2)' > tools/json.py; git commit -qm x", "python3 build.py && git commit -qm x",
                                  "sed -i '' s/a/b/ tools/check.py; git commit -qm x", "uniq f tools/check.py; git commit -qm x", "find tools -delete; git commit -qm x",
                                  "script -q tools/check.py cat f; git commit -qm x", "synthesis worktree land .; git commit -qm x",
                                  *(f"{first}; git commit -qm x" for first in (
                                      "git fetch origin", "git fetch --upload-pac=./tool x", "git push --receive-pack=./tool ../x main", "git push . x:main",
                                      "git ls-remote --upl=./tool x", "git ls-remote ext::./tool", "sort -uo tools/check.py f", "sort --outp=tools/check.py f",
                                      "sort -S1 --compress-prog=./tool f", "rg --hostname-bin=./tool x", "less '+!./tool' f"))])
def test_a_commit_waits_where_its_line_may_change_what_the_repositorys_own_hook_runs(mac, tmp_path, line):
    """git hands its environment on, and the hook runs what the line leaves: other modules, another reader, another script."""
    repo, _ = _own_hook(mac, tmp_path, MEETING)
    assert _verdict(mac, line, repo)


@pytest.mark.parametrize("text, said", [(MEETING, True), (MEETING + "bash tools/more.sh\n", False)])
def test_the_answer_names_the_line_that_needs_no_code_where_there_is_one(mac, tmp_path, text, said):
    repo, _ = _own_hook(mac, tmp_path, text)
    assert ("`git commit` on a line of its own" in _verdict(mac, "python3 build.py && git commit -qm x", repo)) is said
    assert bool(_verdict(mac, "git commit -qm x", repo)) is not said


@pytest.mark.parametrize("first, text", [("#!/bin/zsh", READER), ("#!/usr/bin/env -S PYTHONPATH=lib bash", MEETING), ("#!./tools/bash", READER), ("#!/bin/bash -x", READER),
                                         ("#!/bin/bash", READER + "if true; then echo 'left open\n")])
def test_a_hook_the_guard_does_not_read_as_a_typed_line_is_judged_by_the_folder_it_names(mac, tmp_path, first, text):
    repo, _ = _own_hook(mac, tmp_path, text, first)
    assert _verdict(mac, "git commit -qm x", repo)
