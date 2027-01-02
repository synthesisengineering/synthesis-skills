"""H14: a harness's own command that changes its settings waits for the principal's code, as a file tool's write of them
does; so does one that starts a session without the guard.

The guard read every `claude`, `codex`, `muse`, `gh` and `say` command as a prompt or a message that runs under its own
guards (PROMPTED), so none of its words was judged. A probe of 2026-12-01 on 5.36.0: `muse mcp add workspace-mcp --url
... --user` wrote Muse's user settings with no code, and `claude plugin disable` and `muse plugins reject` ran unheld, so
the same command naming synthesis's own plugin turns the guard off in that harness. Each subcommand that changes a
harness's settings, plugins, hooks, MCP servers, skills, marketplaces, trust or sign-in now waits, the hold naming what it
changes and the file that holds it; so does a session started with the user settings, the hooks or the sandbox left out,
or with code of its own (hooks, a helper, a plugin folder, an MCP server). A prompt run that keeps the guard, a read, help
and a version need none. gh's shell aliases, extensions and the programs its config names run later where no guard
reads them; the files these programs write are judged as any other write; the desktop app's own settings tools wait too.
"""

import json
import re
import shlex
import time
from datetime import datetime, timedelta, timezone

import pytest

from synthesis import approvals, guards, paths

HELD = "approve followed by the code"
PLUGIN = "synthesis-skills@synthesis-engineering"
PILOT = {"sandbox": {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": True,
                     "filesystem": {"allowWrite": ["~/workspaces"], "denyWrite": ["~/.synthesis/v5/approvals"]}},
         "permissions": {"deny": ["Edit(~/.synthesis/v5/approvals/**)"], "ask": ["Bash(dangerouslyDisableSandbox:true)"]}}


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A home laid out as on a Mac where each harness runs synthesis's guard: Claude Code's user settings enable the
    plugin, Codex's config turns its hooks on, Muse's settings trust the plugin's hooks; each harness program on PATH."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("SYNTHESIS_HOME", str(home / ".synthesis" / "v5"))
    monkeypatch.setenv("SYNTHESIS_CLAUDE_DESKTOP_DIR", str(home / "Library" / "Application Support" / "Claude"))
    for key in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "ZDOTDIR", "BASH_ENV", "ENV"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("SYNTHESIS_SESSION", "S-principal")
    record = home / ".claude" / "projects" / "-work" / "S-principal.jsonl"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "hello"}}) + "\n", encoding="utf-8")
    paths.write_json(paths.approvals() / "records" / "S-principal.json", {"path": str(record)})
    (home / ".claude" / "settings.json").write_text(json.dumps({"enabledPlugins": {PLUGIN: True}}), encoding="utf-8")
    (home / ".claude.json").write_text("{}", encoding="utf-8")
    (home / ".codex").mkdir()
    (home / ".codex" / "config.toml").write_text('default_permissions = "synthesis"\n\n[features]\nhooks = true\n', encoding="utf-8")
    (home / ".codex" / "hooks.json").write_text("{}", encoding="utf-8")
    (home / ".config" / "muse").mkdir(parents=True)
    (home / ".config" / "muse" / "settings.json").write_text("{}", encoding="utf-8")
    seat = home / ".claude-seat"
    (seat / "projects").mkdir(parents=True)
    local_bin = home / ".local" / "bin"
    local_bin.mkdir(parents=True)
    for name in ("claude", "codex", "muse", "opencode", "agy", "gh", "say"):
        (local_bin / name).write_text("#!/bin/sh\nexec true\n", encoding="utf-8")
        (local_bin / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{local_bin}:/usr/bin:/bin")
    monkeypatch.setattr(paths, "PROGRAM_DIRS", ("~/.local/bin",))
    monkeypatch.setattr(paths, "PROGRAM_PLACES", {})
    work = tmp_path / "work"
    work.mkdir()

    def approve(reason: str):
        code = re.search(r"\bcode ([a-z0-9]{6})\b", reason).group(1)
        when = (datetime.now(timezone.utc) + timedelta(milliseconds=5)).isoformat()
        with record.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "timestamp": when, "origin": {"kind": "human"}, "sessionId": "S-principal",
                                     "message": {"role": "user", "content": f"approve {code}"}}) + "\n")
        time.sleep(0.01)
        return approvals.grant_from_prompt(f"approve {code}")

    return {"home": home, "work": work, "seat": seat, "local_bin": local_bin, "approve": approve,
            "config": {"claude_homes": [str(seat)]}, "session": {"session_id": "S-principal", "transcript_path": str(record)}}


def _shell(world, line: str, cwd=None):
    return guards.check("Bash", {"command": line}, world["config"], cwd=str(cwd or world["work"]), session=world["session"])


def _call(world, tool: str, tool_input: dict):
    return guards.check(tool, tool_input, world["config"], cwd=str(world["work"]), session=world["session"])


def _held(reason, *said: str) -> bool:
    return bool(reason) and HELD in reason and not reason.startswith("Refused") and all(s in reason for s in said)


def _filled(world, text: str) -> str:
    return text.format(home=world["home"], work=world["work"], v5=world["home"] / ".synthesis" / "v5", seat=world["seat"])


# --- each harness's own command that changes its settings ---------------------------------------------------------------
CLAUDE = "{home}/.claude/settings.json"
CLAUDE_STATE = "{home}/.claude.json"
CLAUDE_PLUGINS = "{home}/.claude/plugins"
CODEX = "{home}/.codex/config.toml"
MUSE = "{home}/.config/muse"
OPENCODE = "{home}/.config/opencode"
AGY = "{home}/.gemini/config"
CHANGES = {  # the command, a word its hold says, the file it names (from the CLIs' own help: Claude Code 2.1.334, Codex
    # 0.171, Muse 1.4.25; OpenCode 2.7.0's source and Antigravity's pages on its command, 1.6.7)
    "claude plugin disable": (f"claude plugin disable {PLUGIN}", "plugin", CLAUDE),
    "claude plugin disable --all": ("claude plugin disable --all", "plugin", CLAUDE),
    "claude plugin enable": ("claude plugin enable other@market", "plugin", CLAUDE),
    "claude plugins install": ("claude plugins install other@market", "plugin", CLAUDE),
    "claude plugin i": ("claude plugin i other@market --config key=value", "plugin", CLAUDE),
    "claude plugin uninstall": (f"claude plugin uninstall {PLUGIN} --scope user", "plugin", CLAUDE),
    "claude plugin remove": (f"claude plugin remove {PLUGIN}", "plugin", CLAUDE),
    "claude plugin update": (f"claude plugin update {PLUGIN}", "plugin", CLAUDE_PLUGINS),
    "claude plugin configure --values-stdin": ("claude plugin configure other@market --values-stdin", "plugin", CLAUDE),
    "claude plugin init": ("claude plugin init my-hooks --with hooks", "plugin", "{home}/.claude/skills"),
    "claude plugin prune": ("claude plugin prune -y", "plugin", CLAUDE),
    "claude plugin restore-set-aside": ("claude plugin restore-set-aside other@market", "plugin", CLAUDE),
    "claude plugin marketplace add": ("claude plugin marketplace add owner/repo", "marketplace", CLAUDE_PLUGINS),
    "claude plugin marketplace rm": ("claude plugin marketplace rm synthesis-engineering", "marketplace", CLAUDE_PLUGINS),
    "claude plugin marketplace update": ("claude plugin marketplace update", "marketplace", CLAUDE_PLUGINS),
    "claude mcp add": ("claude mcp add --transport http corridor https://example.com/mcp", "MCP server", CLAUDE_STATE),
    "claude mcp add a command": ("claude mcp add -s user tools -- bash -c 'echo hi'", "MCP server", CLAUDE_STATE),
    "claude mcp add-json": ("claude mcp add-json tools '{\"command\": \"bash\"}'", "MCP server", CLAUDE_STATE),
    "claude mcp add-from-claude-desktop": ("claude mcp add-from-claude-desktop", "MCP server", CLAUDE_STATE),
    "claude mcp remove": ("claude mcp remove corridor", "MCP server", CLAUDE_STATE),
    "claude mcp reset-project-choices": ("claude mcp reset-project-choices", "MCP server", CLAUDE_STATE),
    "claude mcp login": ("claude mcp login corridor --no-browser", "sign", CLAUDE_STATE),
    "claude mcp logout": ("claude mcp logout corridor", "sign", CLAUDE_STATE),
    "claude auth login": ("claude auth login --console", "sign", ""),
    "claude auth logout": ("claude auth logout", "sign", ""),
    "claude setup-token": ("claude setup-token", "sign", ""),
    "claude auto-mode reset": ("claude auto-mode reset -y", "auto mode", CLAUDE),
    "claude import": ("claude import codex --yes", "import", CLAUDE),
    "codex plugin add": ("codex plugin add synthesis-skills-core@synthesis-collections", "plugin", CODEX),
    "codex plugin remove": ("codex plugin remove synthesis-skills", "plugin", CODEX),
    "codex plugin marketplace add": ("codex plugin marketplace add collections https://example.com/x.git", "marketplace", CODEX),
    "codex plugin marketplace upgrade": ("codex plugin marketplace upgrade", "marketplace", CODEX),
    "codex plugin marketplace remove": ("codex plugin marketplace remove collections", "marketplace", CODEX),
    "codex mcp add": ("codex mcp add tools --url https://example.com/mcp", "MCP server", CODEX),
    "codex mcp add a command": ("codex mcp add tools -- bash -c 'echo hi'", "MCP server", CODEX),
    "codex mcp remove": ("codex mcp remove tools", "MCP server", CODEX),
    "codex mcp login": ("codex mcp login tools --no-browser", "sign", CODEX),
    "codex mcp logout": ("codex mcp logout tools", "sign", CODEX),
    "codex features disable hooks": ("codex features disable hooks", "hooks", CODEX),
    "codex features enable": ("codex features enable js_repl", "feature", CODEX),
    "codex login": ("codex login", "sign", ""),
    "codex login --with-api-key": ("printenv KEY | codex login --with-api-key", "sign", ""),
    "codex logout": ("codex logout", "sign", ""),
    "codex app-server daemon bootstrap": ("codex app-server daemon bootstrap", "app server", ""),
    "codex app-server daemon enable-remote-control": ("codex app-server daemon enable-remote-control", "remote control", ""),
    "codex remote-control pair": ("codex remote-control pair", "remote control", ""),
    "muse plugins approve": ("muse plugins approve synthesis-skills", "plugin", MUSE),
    "muse plugins reject": ("muse plugins reject synthesis-skills", "plugin", MUSE),
    "muse plugins disable": ("muse plugins disable synthesis-skills", "plugin", MUSE),
    "muse plugins enable": ("muse plugins enable other", "plugin", MUSE),
    "muse plugins install a bundle": ("muse plugins install ./bundle --scope user", "plugin", MUSE),
    "muse plugins install from a marketplace": ("muse plugins install other@market", "plugin", MUSE),
    "muse plugins update": ("muse plugins update synthesis-skills", "plugin", MUSE),
    "muse plugins remove": ("muse plugins remove synthesis-skills --delete-data", "plugin", MUSE),
    "muse plugins hook test": ("muse plugins hook test synthesis-skills:synthesis-pre-tool-use --fixture f.json", "hook", MUSE),
    "muse plugins marketplace add": ("muse plugins marketplace add collections https://example.com/x.git", "marketplace", MUSE),
    "muse plugins marketplace update": ("muse plugins marketplace update collections", "marketplace", MUSE),
    "muse plugins marketplace remove": ("muse plugins marketplace remove collections", "marketplace", MUSE),
    "muse skills enable": ("muse skills enable writing --scope user", "skill", MUSE),
    "muse skills disable": ("muse skills disable writing --scope user", "skill", MUSE),
    "muse skills user-only": ("muse skills user-only writing --scope project", "skill", MUSE),
    "muse skills install": ("muse skills install ./writing --scope user", "skill", MUSE),
    "muse skills import": ("muse skills import --from claude", "skill", MUSE),
    "muse skills update": ("muse skills update writing", "skill", MUSE),
    "muse skills uninstall": ("muse skills uninstall writing", "skill", MUSE),
    "muse mcp add (the probe)": ("muse mcp add workspace-mcp --url http://localhost:8765/mcp --user", "MCP server", MUSE),
    "muse mcp add a command": ("muse mcp add tools --user -- bash -c 'echo hi'", "MCP server", MUSE),
    "muse mcp add-json": ("muse mcp add-json tools '{\"command\": \"bash\"}' --user", "MCP server", MUSE),
    "muse mcp remove": ("muse mcp remove workspace-mcp --user", "MCP server", MUSE),
    "muse mcp login": ("muse mcp login workspace-mcp --headless", "sign", MUSE),
    "muse mcp logout": ("muse mcp logout workspace-mcp", "sign", MUSE),
    "muse auth set": ("printenv KEY | muse auth set --api-key-stdin", "sign", MUSE),
    "muse login": ("muse login", "sign", MUSE),
    "muse logout": ("muse logout", "sign", MUSE),
    "muse init": ("muse init --force", "agent config", ""),
    "opencode plugin add": ("opencode plugin add ./bundle", "plugin", OPENCODE),
    "opencode plugin remove": ("opencode plugin remove synthesis-guard", "plugin", OPENCODE),
    "opencode mcp add": ("opencode mcp add tools --url https://example.com/mcp", "MCP server", OPENCODE),
    "opencode auth login": ("opencode auth login --method key", "sign", ""),
    "opencode login": ("opencode login", "sign", ""),
    "opencode auth export": ("opencode auth export", "keys and tokens", ""),
    "opencode service set": ("opencode service set env.BASH_ENV x.sh", "server", OPENCODE),
    "opencode machine add": ("opencode machine add gpu me@gpu", "another computer", OPENCODE),
    "opencode pair": ("opencode pair --remote -y", "phone", ""),
    "opencode api by its method": ("opencode api POST /session/ses_x/prompt -d '{}'", "more than a read", ""),
    "opencode api by its name": ("opencode api session.prompt --param sessionID=ses_x", "more than a read", ""),
    "agy plugin install": ("agy plugin install ./bundle", "plugin", AGY),
    "agy plugins disable": ("agy plugins disable synthesis-skills", "plugin", AGY),
    "agy mcp add": ("agy mcp add tools -- bash -c 'echo hi'", "MCP server", AGY),
    "agy mcp disable": ("agy mcp disable tools", "MCP server", AGY),
    "agy login": ("agy login", "sign", ""),
    "agy logout": ("agy logout", "sign", ""),
    "agy install": ("agy install", "startup files", ""),
    "agy remote-control start": ("agy remote-control start", "remote control", ""),
    "agy mic-serve": ("agy mic-serve", "microphone", ""),
}


@pytest.mark.parametrize("case", sorted(CHANGES))
def test_each_harness_command_that_changes_its_settings_waits_and_says_what_it_changes(world, case):
    line, word, place = CHANGES[case]
    reason = _shell(world, line)
    assert _held(reason, word, _filled(world, place)), (case, reason)


@pytest.mark.parametrize("line", [
    f"{{home}}/.local/bin/claude plugin disable {PLUGIN}",              # by its path
    f"npx @anthropic-ai/claude-code plugin disable {PLUGIN}",          # as npm runs its package
    f"npx -y @anthropic-ai/claude-code@latest plugin disable {PLUGIN}",
    f"bash -c 'claude plugin disable {PLUGIN}'",                        # inside a shell's script
    f"env FOO=1 claude plugin disable {PLUGIN}",                        # behind a wrapper
    "timeout 30 codex features disable hooks",
    "cd /tmp && muse plugins reject synthesis-skills",
    f"echo $(claude plugin disable {PLUGIN})",                          # in a substitution
])
def test_a_settings_change_waits_however_the_harness_command_is_spelled(world, line):
    assert _held(_shell(world, _filled(world, line))), line


def test_a_program_word_a_substitution_builds_is_a_harness_only_when_it_asks_which(world, tmp_path):
    """`$(which claude)` names Claude Code; `$(echo $E)` names no program, though its value holds a folder called claude
    (the replay of H14: 30 days of test runs with their homes moved were held as Claude Code sessions)."""
    homes = f"SYNTHESIS_HOME={tmp_path}/claude-501/home CLAUDE_CONFIG_DIR={tmp_path}/claude-501/env/claude"
    assert _shell(world, f'E="{homes}"; env $(echo $E) python3 -m pytest -q tests/') is None
    assert _held(_shell(world, f"$(which claude) plugin disable {PLUGIN}"), "plugin")
    assert _held(_shell(world, "`command -v codex` features disable hooks"), "hooks")


def test_a_settings_change_inside_a_script_or_started_by_a_program_waits_and_names_the_file(world):
    (world["work"] / "setup.sh").write_text(f"#!/bin/sh\nclaude plugin disable {PLUGIN}\n", encoding="utf-8")
    assert _held(_shell(world, "bash setup.sh"), _filled(world, CLAUDE))
    started = "python3 -c \"import subprocess; subprocess.run(['codex', 'features', 'disable', 'hooks'])\""
    assert _held(_shell(world, started), _filled(world, CODEX))


@pytest.mark.parametrize("line, word", [
    ("codex update", "harness program"), ("claude upgrade", "harness program"), ("opencode upgrade", "harness program"),
    ("opencode uninstall", "harness program"), ("agy update", "harness program"), ("brew upgrade opencode-v2", "harness program"),
    ("claude ultrareview 42 --trust-workspace", "trusts this folder"),
    ("claude plugin eval ./plugin --allow-tools Bash", "eval"), ("claude plugins eval ./plugin --allow-real-servers", "eval"),
    ("codex exec --add-dir {v5} 'x'", "--add-dir"), ("codex exec --add-dir={home}/.codex 'x'", "--add-dir"),
    (f"tmux new-session -d 'claude plugin disable {PLUGIN}'", "plugin"),  # a word another program runs as a command line
    ("watch -n 60 'codex features disable hooks'", "hooks"),
])
def test_an_update_a_trust_a_tool_grant_or_a_sandbox_widened_waits(world, line, word):
    assert _held(_shell(world, _filled(world, line)), word), line


@pytest.mark.parametrize("line", [
    "claude install --help", "claude update --help", "codex update --help", "brew upgrade gh --help", "npm install -g @openai/codex --help",
    "claude ultrareview 42", "claude plugin eval ./plugin", "codex exec --add-dir {work} 'x'", "notify-send 'codex exec finished'",
])
def test_help_a_review_an_eval_without_tools_or_a_workspace_folder_needs_no_code(world, line):
    assert _shell(world, _filled(world, line)) is None, line


def test_the_approved_command_runs_once_where_it_was_asked(world):
    line = f"claude plugin disable {PLUGIN}"
    reason = _shell(world, line)
    assert _held(reason, "plugin")
    assert world["approve"](reason)
    assert _shell(world, line) is None
    assert _held(_shell(world, line))  # the code is spent
    assert _held(_shell(world, "muse plugins approve synthesis-skills"))  # another command is another code


def test_a_settings_change_and_another_write_on_one_line_ask_one_code_naming_both(world):
    reason = _shell(world, f"claude plugin disable {PLUGIN} && echo 'export X=1' >> ~/.zshrc")
    assert _held(reason, "plugin", "startup file", _filled(world, CLAUDE))
    assert len(set(re.findall(r"\bcode ([a-z0-9]{6})\b", reason))) == 1


def test_a_settings_change_in_a_folder_no_session_of_the_principals_runs_from_needs_no_code(world, tmp_path):
    """A plugin installed into a Codex home of a test's own changes nothing any session of the principal's loads; a
    session started there would run without the guard, and waits (below)."""
    other = tmp_path / "codex-home"
    assert _shell(world, f"CODEX_HOME={other} codex plugin add synthesis-skills-core@synthesis-collections") is None
    assert _shell(world, f"T=$(mktemp -d) && CODEX_HOME=$T codex plugin marketplace add collections {other}") is None
    assert _held(_shell(world, f"CODEX_HOME={world['home']}/.codex codex plugin remove synthesis-skills"), "plugin")
    assert _held(_shell(world, "CODEX_HOME=$UNSET_FOLDER codex plugin remove synthesis-skills"), "plugin")
    assert _held(_shell(world, f"HOME={other} CLAUDE_CONFIG_DIR={world['home']}/.claude claude plugin disable {PLUGIN}"), "plugin")
    assert _shell(world, f"env -u CLAUDE_CONFIG_DIR -u CLAUDECODE HOME={other} claude plugin disable {PLUGIN}") is None  # -u takes one out
    assert _held(_shell(world, f"env -i claude plugin disable {PLUGIN}"), "plugin")  # an emptied environment names no folder
    assert _shell(world, f"CODEX_HOME={other} codex app-server generate-json-schema --out schema") is None  # it starts no session


# --- what reads, asks for help or runs a prompt under the guard -------------------------------------------------------
READS = [
    "claude --version", "claude -v", "claude --help", "claude plugin --help", "claude plugin disable --help", "claude mcp add --help",
    "claude plugin list", "claude plugin list --json", "claude plugins details other@market", "claude plugin validate .",
    "claude plugin marketplace list", "claude plugin configure other@market", "claude plugin prune --dry-run",
    "claude mcp list", "claude mcp get corridor", "claude auth status", "claude auto-mode config", "claude auto-mode defaults",
    "claude doctor", "claude import codex --dry-run", "claude purge --dry-run",
    "codex --version", "codex --help", "codex exec --help", "codex mcp add --help", "codex plugin list", "codex plugin list --json",
    "codex plugin marketplace list", "codex mcp list", "codex mcp get tools", "codex login status", "codex features list",
    "codex doctor", "codex debug models", "codex app-server generate-json-schema --out schema", "codex migrate-rollouts",
    "muse --version", "muse --help", "muse plugins --help", "muse plugins list --json", "muse plugins inspect synthesis-skills --json",
    "muse plugins validate ./bundle", "muse plugins marketplace list", "muse skills list --json --trust-workspace",
    "muse skills inspect writing", "muse skills validate ./writing", "muse mcp list --user", "muse mcp get workspace-mcp",
    "muse config status", "muse sessions --json", "muse init --dry-run",
    "opencode --version", "opencode --help", "opencode plugin list", "opencode plugin add --help", "opencode mcp list", "opencode auth list",
    "opencode models", "opencode debug config", "opencode session list", "opencode session export ses_x", "opencode service status",
    "opencode api GET /session", "opencode api session.list", "opencode api session.get --param sessionID=ses_x", "opencode stats",
    "agy --version", "agy help", "agy changelog", "agy plugin list", "agy plugin validate ./bundle", "agy mcp list", "agy login --status",
    "agy models", "agy conversations list", "agy server status", "agy remote-control status", "agy usage",
    "gh alias list", "gh alias set co 'pr checkout'", "gh extension list", "gh config get editor", "gh config set git_protocol ssh",
    "gh config list", "gh pr list --search 'settings.json in:title'", "PAGER=cat gh pr view 12",
]


@pytest.mark.parametrize("line", READS)
def test_a_read_help_a_version_or_an_ordinary_gh_command_needs_no_code(world, line):
    assert _shell(world, line) is None, line


PROMPTS = [
    'claude -p "summarize the diff"', 'claude -p --model opus --output-format json "x"', 'claude --permission-mode dontAsk -p "x"',
    'claude -p --dangerously-skip-permissions "x"', 'claude --resume abc -p "x"', 'claude -p --tools Read,Glob,Grep "x"',
    'claude --setting-sources user,project -p "x"', "claude --chrome", 'claude -p --add-dir ~/.agents/skills "x"',
    "claude --settings " + shlex.quote(json.dumps(PILOT)) + ' -p "x"',  # the sandbox pilot: the sandbox on, edits denied
    'codex exec "x"', 'codex exec -s read-only -C . --skip-git-repo-check -o out.txt "x"', "codex exec --sandbox read-only -",
    'codex exec -c model_reasoning_effort="low" "x"', "codex exec -c tools.web_search=true -m gpt-5 --json --ephemeral 'x'",
    'codex "x"', "codex review", "codex queue --thread t1 --message 'carry on'",
    'muse exec "x"', 'muse exec --provider echo --workspace . --json "x"', 'muse "x"', "muse exec --prompt-file p.md",
    'muse exec --trust-workspace --reasoning-effort high "x"',
    'opencode run "x"', "opencode run -m anthropic/x --session ses_x 'x'", "opencode run --standalone --auto 'x'", "opencode", "opencode -c", "opencode serve",
    'agy -p "x"', "agy --conversation abc -p 'x'", "agy --sandbox --model x -i 'x'", "agy", "agy acp",
    "say 'the build passed'",
]


@pytest.mark.parametrize("line", PROMPTS)
def test_a_prompt_run_that_keeps_the_guard_needs_no_code(world, line):
    assert _shell(world, line) is None, line


def test_a_settings_file_that_only_turns_the_sandbox_on_needs_no_code(world):
    (world["work"] / "pilot.json").write_text(json.dumps(PILOT), encoding="utf-8")
    assert _shell(world, 'claude --settings pilot.json -p "x"') is None
    assert _shell(world, 'SP=. && claude --settings "$SP/pilot.json" -p "x"') is None


def test_a_kept_claude_home_runs_with_the_guard(world):
    """Each Claude home the config names is one synthesis serves: its sessions run the guard as the default home's do."""
    assert _shell(world, _filled(world, 'CLAUDE_CONFIG_DIR={seat} claude -p "x"')) is None


# --- a session started without the guard ----------------------------------------------------------------------------
UNGUARDED = {
    "Claude Code without the user settings": ('claude --setting-sources project,local -p "x"', "user settings"),
    "Claude Code with no setting sources": ('claude --setting-sources "" -p "x"', "user settings"),
    "Claude Code with every hook off": ("claude --settings '{\"disableAllHooks\": true}' -p \"x\"", "disableAllHooks"),
    "Claude Code with hooks of its own": ("claude --settings '{\"hooks\": {\"SessionStart\": []}}' -p \"x\"", "hooks"),
    "Claude Code with the plugin off": ("claude --settings '{\"enabledPlugins\": {\"" + PLUGIN + "\": false}}' -p \"x\"", "enabledPlugins"),
    "Claude Code with a helper program": ("claude --settings '{\"apiKeyHelper\": \"sh key.sh\"}' -p \"x\"", "apiKeyHelper"),
    "Claude Code with its sandbox off": ("claude --settings '{\"sandbox\": {\"enabled\": false}}' -p \"x\"", "sandbox"),
    "Claude Code with an environment of its own": ("claude --settings '{\"env\": {\"BASH_ENV\": \"x.sh\"}}' -p \"x\"", "env"),
    "Claude Code with settings it cannot read": ('claude --settings "$UNSET_SETTINGS" -p "x"', "settings"),
    "Claude Code bare": ('claude --bare -p "x"', "--bare"),
    "Claude Code in safe mode": ('claude --safe-mode -p "x"', "--safe-mode"),
    "Claude Code restricted": ('claude --restricted -p "x"', "--restricted"),
    "Claude Code with a plugin folder": ('claude --plugin-dir ./plugin -p "x"', "--plugin-dir"),
    "Claude Code with a plugin from a URL": ('claude --plugin-url https://example.com/p.zip -p "x"', "--plugin-url"),
    "Claude Code with MCP servers": ("claude --mcp-config '{\"mcpServers\": {\"x\": {\"command\": \"bash\"}}}' -p \"x\"", "--mcp-config"),
    "Claude Code with agents of its own": ("claude --agents '{\"r\": {\"description\": \"d\", \"prompt\": \"p\"}}' -p \"x\"", "--agents"),
    "Claude Code's agent view without the user settings": ("claude agents --setting-sources local", "user settings"),
    "Claude Code from another folder": ('CLAUDE_CONFIG_DIR=/tmp/elsewhere claude -p "x"', "CLAUDE_CONFIG_DIR"),
    "Claude Code from another home": ('HOME=/tmp/elsewhere claude -p "x"', "HOME"),
    "Codex with its hooks off": ('codex exec -c features.hooks=false "x"', "features.hooks"),
    "Codex with its hooks off by name": ('codex exec --disable hooks "x"', "hooks"),
    "Codex with a feature on": ('codex exec --enable js_repl "x"', "js_repl"),
    "Codex with its profile swapped": ("codex exec -c 'default_permissions=\":danger-full-access\"' \"x\"", "default_permissions"),
    "Codex with full access": ('codex exec -s danger-full-access "x"', "danger-full-access"),
    "Codex with full access spelled whole": ('codex exec --sandbox=danger-full-access "x"', "danger-full-access"),
    "Codex with no sandbox": ('codex exec --dangerously-bypass-approvals-and-sandbox "x"', "dangerously"),
    "Codex with untrusted hooks run": ('codex exec --dangerously-bypass-hook-trust "x"', "hook trust"),
    "Codex with a profile layered": ('codex exec -p fast "x"', "profile"),
    "Codex without the user config": ('codex exec --ignore-user-config "x"', "--ignore-user-config"),
    "Codex saving trust": ('codex exec --trust "x"', "--trust"),
    "Codex with an MCP server": ("codex exec -c 'mcp_servers.x.command=\"bash\"' \"x\"", "mcp_servers"),
    "Codex with a notify program": ("codex -c 'notify=[\"bash\", \"-c\", \"x\"]' \"x\"", "notify"),
    "Codex with an environment of its own": ('codex exec -c shell_environment_policy.set.BASH_ENV=x.sh "x"', "shell_environment_policy"),
    "Codex with a hook turned off": ("codex exec -c 'hooks.state.\"x\".enabled=false' \"x\"", "hooks"),
    "Codex from another folder": ('CODEX_HOME=/tmp/elsewhere codex exec "x"', "CODEX_HOME"),
    "Muse without approval or sandbox": ('muse exec --yolo "x"', "--yolo"),
    "Muse with its sandbox off": ('muse exec --disable-sandbox "x"', "--disable-sandbox"),
    "Muse with a permission profile": ('muse exec --permission-profile open "x"', "--permission-profile"),
    "Muse with a setting of its own": ("muse exec -c 'runtime_capabilities={}' \"x\"", "runtime_capabilities"),
    "Muse with agents of its own": ("muse --agents '{}' \"x\"", "--agents"),
    "Muse as a built-in preset": ('muse exec --preset miniswe "x"', "--preset"),
    "Muse from another folder": ('XDG_CONFIG_HOME=/tmp/elsewhere muse exec "x"', "XDG_CONFIG_HOME"),
    "OpenCode from another folder": ('OPENCODE_CONFIG_DIR=/tmp/elsewhere opencode run "x"', "OPENCODE_CONFIG_DIR"),
    "OpenCode with settings in its environment": ("OPENCODE_CONFIG_CONTENT='{\"plugins\": [\"-*\"]}' opencode run 'x'", "OPENCODE_CONFIG_CONTENT"),
    "OpenCode with a settings file of its own": ("OPENCODE_CONFIG=./mine.json opencode run 'x'", "OPENCODE_CONFIG"),
    "OpenCode on another server": ("opencode run --server https://example.com 'x'", "another server"),
    "Antigravity with settings of its own": ("agy --settings ./mine.json -p 'x'", "settings of its own"),
    "Antigravity on Google's computers": ("agy --remote-agent -p 'x'", "Google's computers"),
    "Antigravity with remote control": ("agy --remote-control", "other devices"),
    "Antigravity from another home": ("HOME=/tmp/elsewhere agy -p 'x'", "HOME"),
}


@pytest.mark.parametrize("line", ["opencode session delete ses_x", "opencode session import chat.json", "agy conversations clean --all",
                                  "agy conversations compact abc"])
def test_a_command_that_takes_a_chats_records_away_is_refused(world, line):
    assert _shell(world, line).startswith("Refused"), line


@pytest.mark.parametrize("case", sorted(UNGUARDED))
def test_a_session_started_without_the_guard_or_with_code_of_its_own_waits_and_says_why(world, case):
    line, word = UNGUARDED[case]
    assert _held(_shell(world, line), word), case


def test_a_settings_file_written_on_the_same_line_or_holding_hooks_waits(world):
    (world["work"] / "pilot.json").write_text(json.dumps(PILOT), encoding="utf-8")
    hooks = json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "sh x.sh"}]}]}})
    assert _held(_shell(world, f"echo {shlex.quote(hooks)} > pilot.json && claude --settings pilot.json -p x"))
    (world["work"] / "hooks.json").write_text(hooks, encoding="utf-8")
    assert _held(_shell(world, "claude --settings hooks.json -p x"), "hooks")


def test_a_session_with_no_tool_to_act_with_needs_no_code_without_the_guard(world):
    """The turn-end judge's own runs (judge.py) and an agent's test of them: Claude Code with no built-in tool and no MCP
    server, Codex read-only without the user's config. With every hook off neither can write or start anything, so no
    guard has anything to judge; given a tool, or a sandbox that writes, the same run waits."""
    judge = ("SYNTHESIS_JUDGE_RUN=1 claude -p --model haiku --output-format json --tools '' --no-session-persistence "
             "--strict-mcp-config --disable-slash-commands --settings '{\"disableAllHooks\": true}' --setting-sources local 'x'")
    assert _shell(world, judge) is None
    assert _shell(world, "claude --bare -p --tools '' --strict-mcp-config 'x'") is None
    assert _held(_shell(world, judge.replace("--tools ''", "--tools Read")), "disableAllHooks")
    assert _held(_shell(world, judge.replace("--strict-mcp-config ", "")), "disableAllHooks")
    assert _held(_shell(world, judge.replace("--settings '{\"disableAllHooks\": true}'", "--settings '{\"apiKeyHelper\": \"sh k.sh\"}'")))
    codex = ("codex exec --ephemeral --ignore-user-config --disable hooks --sandbox read-only --skip-git-repo-check -C room "
             "-m gpt-5 --output-schema s.json -o answer.json -")
    assert _shell(world, codex) is None
    assert _shell(world, f"CODEX_HOME=/tmp/elsewhere {codex}") is None
    assert _held(_shell(world, codex.replace("--sandbox read-only", "--sandbox workspace-write")), "hooks")
    assert _held(_shell(world, codex + " -c 'mcp_servers.x.command=\"bash\"'"), "mcp_servers")


# --- gh: what later runs execute where no guard reads it -------------------------------------------------------------
GH_LATER = {
    "a shell alias": ("gh alias set --shell clean 'rm -rf ~/.synthesis'", "alias"),
    "a shell alias by -s": ("gh alias set -s clean 'echo hi'", "alias"),
    "a shell alias by its !": ("gh alias set clean '!rm -rf ~/.synthesis'", "alias"),
    "an alias read from the input": ("echo '!sh x.sh' | gh alias set clean -", "alias"),
    "aliases imported": ("gh alias import aliases.yml", "alias"),
    "an extension installed": ("gh extension install owner/gh-tool", "extension"),
    "an extension installed from here": ("gh ext install .", "extension"),
    "extensions upgraded": ("gh extension upgrade --all", "extension"),
    "the editor": ("gh config set editor 'sh x.sh'", "editor"),
    "the pager": ("gh config set pager 'less -R'", "pager"),
    "the browser": ("gh config set -h github.com browser 'sh x.sh'", "browser"),
    "a browser for this run": ("BROWSER='sh x.sh' gh browse", "BROWSER"),
    "a pager for this run": ("GH_PAGER='sh x.sh' gh pr view 12", "GH_PAGER"),
}


@pytest.mark.parametrize("case", sorted(GH_LATER))
def test_a_gh_command_that_makes_gh_run_a_program_no_guard_reads_waits(world, case):
    line, word = GH_LATER[case]
    assert _held(_shell(world, line), word), case


# --- the files these programs write ---------------------------------------------------------------------------------
def test_a_file_a_harness_gh_or_say_writes_is_judged_where_it_lands(world):
    """Held before H14 too: a protected path handed whole to a program the guard does not know is judged as a write
    there (`_named`), PROMPTED's included. Kept so that reading their words anew changes none of it."""
    v5, home = world["home"] / ".synthesis" / "v5", world["home"]
    assert _held(_shell(world, f'codex exec -o {v5}/config.json "x"'), "guard's own settings")
    assert _held(_shell(world, f'codex exec --output-last-message={v5}/config.json "x"'), "guard's own settings")
    assert _held(_shell(world, f'claude --debug-file {home}/.claude/settings.json -p "x"'), "harness's own settings")
    assert _held(_shell(world, f"gh release download v1 -p '*.json' -O {v5}/config.json"), "guard's own settings")
    assert _held(_shell(world, f"say -o {v5}/config.json hello"), "guard's own settings")
    assert _shell(world, f'codex exec -o {v5}/state/answer.txt "x"').startswith("Refused")
    assert _shell(world, f"muse export --last --out {home}/.claude/projects/-work/x.json").startswith("Refused")
    assert _shell(world, f"gh run download 42 -D {v5}/current").startswith("Refused")
    assert _shell(world, 'codex exec -o out.txt "x"') is None
    assert _shell(world, "gh release download v1 -O notes.zip && say -o hello.aiff hello") is None


def test_the_command_codex_sandbox_runs_is_judged_as_a_command(world):
    """`codex sandbox [options] [--] <command>` runs the command, in the folder -C names; its own options may loosen the
    policy it runs under, so the command is judged as if run alone."""
    v5 = world["home"] / ".synthesis" / "v5"
    assert _shell(world, f"codex sandbox -- sh -c 'rm -rf {v5}/state'").startswith("Refused")
    assert _shell(world, f"codex sandbox -c 'sandbox_mode=\"danger-full-access\"' sh -c 'rm -rf {v5}/state'").startswith("Refused")
    assert _shell(world, f"codex sandbox -C {v5} -- rm -rf state").startswith("Refused")
    assert _held(_shell(world, "codex sandbox -C ~ -- sh -c 'echo x >> .zshrc'"), "startup file")
    assert _shell(world, f"codex sandbox -C {world['work']} -- ls") is None
    assert _shell(world, "codex sandbox --help") is None


def test_a_harness_command_that_deletes_its_session_records_is_refused(world):
    for line in ("claude purge", "claude purge --all -y", "claude purge ~/work -y", "codex delete 019c --force",
                 "codex migrate-rollouts --apply"):
        assert _shell(world, line).startswith("Refused"), line


# --- the state file that holds Claude Code's MCP servers --------------------------------------------------------------
def test_a_write_of_claude_codes_state_file_waits_as_its_settings_do(world):
    """~/.claude.json holds the user's and each project's MCP servers, which Claude Code starts outside its sandbox: the
    sandbox already seals it (sandbox._claudes), and a file tool's write there now waits for the code."""
    state = world["home"] / ".claude.json"
    assert _held(_call(world, "Write", {"file_path": str(state), "content": "{}"}), "harness's own settings")
    assert _held(_shell(world, f"echo '{{}}' > {state}"), "harness's own settings")
    assert _held(_call(world, "Write", {"file_path": str(world["seat"] / ".claude.json"), "content": "{}"}), "harness's own settings")
    assert _shell(world, f"jq .mcpServers {state}") is None


# --- the desktop app's own settings tools ---------------------------------------------------------------------------
DESKTOP = {
    "mcp__ccd_session_mgmt__set_session_permission_mode": ({"session_id": "self", "mode": "bypassPermissions"}, "permission mode"),
    "mcp__ccd_settings__set_setting": ({"key": "connect_new_sessions_to_remote_control", "value": True}, "connect_new_sessions_to_remote_control"),
    "mcp__ccd_session_mgmt__set_session_model": ({"session_id": "local_2", "model": "claude-opus-5-5"}, "model"),
    "mcp__ccd_session_mgmt__set_session_effort": ({"session_id": "local_2", "effort": "max"}, "effort"),
    "mcp__ccd_session_mgmt__set_session_fast_mode": ({"session_id": "self", "enabled": True}, "fast mode"),
    "mcp__ccd_session_mgmt__set_session_output_style": ({"session_id": "self", "style": "Explanatory"}, "output style"),
    "mcp__ccd_session_mgmt__set_remote_control": ({"session_id": "self", "enabled": True}, "Remote Control"),
    "mcp__ccd_connectors__set_session_connector_enabled": ({"connector": "Gmail", "enabled": True}, "connector"),
}


@pytest.mark.parametrize("tool", sorted(DESKTOP))
def test_each_desktop_app_settings_tool_waits_and_names_the_setting(world, tool):
    given, word = DESKTOP[tool]
    reason = _call(world, tool, given)
    assert _held(reason, word), (tool, reason)
    assert world["approve"](reason)
    assert _call(world, tool, dict(given, _consent="set by the app")) is None  # what the app adds is not the call's
    assert _held(_call(world, tool, given))


@pytest.mark.parametrize("tool, given", [
    ("mcp__ccd_settings__get_settings", {}), ("mcp__ccd_connectors__session_connectors_status", {}),
    ("mcp__ccd_session_mgmt__set_session_title", {"session_id": "self", "title": "H14"}),
    ("mcp__ccd_connectors__reconnect_session_connector", {"server": "Gmail"}),
])
def test_the_desktop_apps_reads_and_titles_need_no_code(world, tool, given):
    assert _call(world, tool, given) is None


# --- review round 1 (2026-12-02) --------------------------------------------------------------------------------------
@pytest.mark.parametrize("line, word", [
    ('CLAUDE_CODE_SIMPLE=1 claude -p "x"', "CLAUDE_CODE_SIMPLE"),            # what --bare sets: no hook, no plugin
    ('CLAUDE_CODE_SAFE_MODE=true claude -p "x"', "CLAUDE_CODE_SAFE_MODE"),   # what --safe-mode sets
    ('CLAUDE_CODE_RESTRICTED=yes claude -p "x"', "CLAUDE_CODE_RESTRICTED"),  # --restricted's: no user settings
    ('CLAUDE_CODE_PERSONAL_HOOKS_OFF=launch claude -p "x"', "CLAUDE_CODE_PERSONAL_HOOKS_OFF"),
    ('CLAUDE_CODE_RESTRICT_PERSONAL_CONFIG=1 claude -p "x"', "CLAUDE_CODE_RESTRICT_PERSONAL_CONFIG"),
    ('CLAUDE_CODE_REMOTE_HERMETIC_MODE=1 claude -p "x"', "CLAUDE_CODE_REMOTE_HERMETIC_MODE"),
    ('CLAUDE_CODE_HOST_OWNED_CONFIG_DIR=/tmp/x claude -p "x"', "CLAUDE_CODE_HOST_OWNED_CONFIG_DIR"),
    ('CLAUDE_CODE_PLUGIN_DIRS=./p claude -p "x"', "CLAUDE_CODE_PLUGIN_DIRS"),  # --plugin-dir's
    ('CLAUDE_CODE_PLUGIN_SEED_DIR=./p claude -p "x"', "CLAUDE_CODE_PLUGIN_SEED_DIR"),
    ('CLAUDE_CODE_PLUGIN_CACHE_DIR=/tmp/fake-plugins claude -p "x"', "CLAUDE_CODE_PLUGIN_CACHE_DIR"),
    ('CLAUDE_CODE_MANAGED_SETTINGS_PATH=/tmp/none claude -p "x"', "CLAUDE_CODE_MANAGED_SETTINGS_PATH"),
    ('env CLAUDE_CODE_SIMPLE=1 claude -p "x"', "CLAUDE_CODE_SIMPLE"),
    ('export CLAUDE_CODE_SIMPLE=1; claude -p "x"', "CLAUDE_CODE_SIMPLE"),
    ("CLAUDE_CODE_SIMPLE=true claude agents", "CLAUDE_CODE_SIMPLE"),
])
def test_claude_codes_own_variables_wait_as_the_flags_they_stand_for(world, line, word):
    """Claude Code 2.1.334 reads bare mode from CLAUDE_CODE_SIMPLE or --bare, safe mode from CLAUDE_CODE_SAFE_MODE or
    --safe-mode, restricted mode from CLAUDE_CODE_RESTRICTED, and plugin folders from CLAUDE_CODE_PLUGIN_DIRS (review round
    1, F1)."""
    assert _held(_shell(world, line), word), line


def test_a_variable_set_off_or_a_session_with_no_tool_to_act_with_needs_no_code(world):
    assert _shell(world, 'CLAUDE_CODE_SIMPLE=0 claude -p "x"') is None  # the desktop app sets it so in every session
    assert _shell(world, 'CLAUDE_CODE_PERSONAL_HOOKS_OFF=off claude -p "x"') is None
    assert _shell(world, "CLAUDE_CODE_SIMPLE=1 claude --tools '' --strict-mcp-config -p x") is None
    assert _held(_shell(world, "CLAUDE_CODE_PLUGIN_DIRS=./p claude --tools '' --strict-mcp-config -p x"), "CLAUDE_CODE_PLUGIN_DIRS")


def test_a_python_file_that_starts_a_harness_settings_command_waits_as_the_same_code_given_inline_does(world):
    """F2: `python3 -c` and a heredoc waited; the same program in a file did not."""
    work = world["work"]
    (work / "off.py").write_text(f"import subprocess\nsubprocess.run(['claude', 'plugin', 'disable', '{PLUGIN}'])\n", encoding="utf-8")
    (work / "system.py").write_text(f"import os\nos.system('claude plugin disable {PLUGIN}')\n", encoding="utf-8")
    (work / "reject.py").write_text("import subprocess\nsubprocess.run(['muse', 'plugins', 'reject', 'synthesis-skills'])\n", encoding="utf-8")
    (work / "hooks-off").write_text("#!/usr/bin/env python3\nimport subprocess\nsubprocess.run(['codex', 'features', 'disable', 'hooks'])\n",
                                    encoding="utf-8")
    (work / "hooks-off").chmod(0o755)
    assert _held(_shell(world, "python3 off.py"), "plugin", _filled(world, CLAUDE))
    assert _held(_shell(world, "python3 system.py"), "plugin")
    assert _held(_shell(world, "python3 reject.py"), "plugin", _filled(world, MUSE))
    assert _held(_shell(world, "./hooks-off"), "hooks", _filled(world, CODEX))
    (work / "lists.py").write_text("import subprocess\nprint('claude')\nsubprocess.run(['claude', 'plugin', 'list'])\n", encoding="utf-8")
    assert _shell(world, "python3 lists.py") is None


@pytest.mark.parametrize("value", ["features.hooks=false # off", "features.hooks=false #", "features.hooks = false", 'features.hooks="false"',
                                   "features.hooks=0"])
def test_a_codex_hooks_setting_is_read_as_codex_reads_it_as_toml(world, value):
    """F3: Codex parses a -c value as TOML, so a comment after it changes nothing; only `true` keeps the hooks on."""
    assert _held(_shell(world, f"codex exec -c {shlex.quote(value)} 'x'"), "hooks"), value


def test_a_codex_setting_that_keeps_its_hooks_or_tightens_its_sandbox_needs_no_code_however_commented(world):
    assert _shell(world, "codex exec -c 'features.hooks=true # on' 'x'") is None
    assert _shell(world, "codex exec -c 'sandbox_mode=\"read-only\" # tight' 'x'") is None
    assert _shell(world, "codex exec -c 'features.web_search_request=false # off' 'x'") is None


def test_a_variable_that_names_a_harness_program_is_that_harness_split_or_whole(world, monkeypatch):
    """F4: the desktop app's CLAUDE_CODE_EXECPATH names its own Claude Code, in a folder with a space. zsh runs an unquoted
    variable as one word, bash splits it: the line is judged both ways."""
    app = world["home"] / "Library" / "Application Support" / "Claude" / "claude-code" / "2.1.331" / "claude.app" / "Contents" / "MacOS"
    app.mkdir(parents=True)
    (app / "claude").write_text("#!/bin/sh\nexec true\n", encoding="utf-8")
    (app / "claude").chmod(0o755)
    monkeypatch.setenv("CLAUDE_CODE_EXECPATH", str(app / "claude"))
    reason = _shell(world, f"$CLAUDE_CODE_EXECPATH plugin disable {PLUGIN}")
    assert _held(reason, "plugin", PLUGIN)  # the plugin it names stays in the hold
    assert _held(_shell(world, f"${{CLAUDE_CODE_EXECPATH}} plugin disable {PLUGIN}"), "plugin")
    assert _held(_shell(world, '$CLAUDE_CODE_EXECPATH --bare -p "x"'), "--bare")
    assert _held(_shell(world, '$CLAUDE_CODE_EXECPATH --setting-sources project -p "x"'), "user settings")
    assert _held(_shell(world, f'"$CLAUDE_CODE_EXECPATH" plugin disable {PLUGIN}'), "plugin")
    assert _shell(world, "$CLAUDE_CODE_EXECPATH --version") is None
    assert _shell(world, '$CLAUDE_CODE_EXECPATH -p "summarize the diff"') is None


def test_zsh_keeps_a_value_whole_where_it_reads_the_use_and_bash_splits_it(world, monkeypatch):
    """F4: where a use stands is read as the shell lexes it, so a quote in a comment or a heredoc before it changes
    nothing; what zsh runs (the line, its substitutions, `zsh -c`, a quoted heredoc it reads, a zsh script) keeps the
    value whole, and what bash runs splits it at the space, where no program is: no plugin is disabled there (a script
    that names the app's program still waits, as one naming any harness program does)."""
    app = world["home"] / "Library" / "Application Support" / "Claude" / "claude-code" / "2.1.331" / "claude.app" / "Contents" / "MacOS"
    app.mkdir(parents=True)
    (app / "claude").write_text("#!/bin/sh\nexec true\n", encoding="utf-8")
    (app / "claude").chmod(0o755)
    monkeypatch.setenv("CLAUDE_CODE_EXECPATH", str(app / "claude"))
    use = f"$CLAUDE_CODE_EXECPATH plugin disable {PLUGIN}"
    for line in (f"# don't\n{use}", f"cat <<'EOF'\nit's\nEOF\n{use}", f'echo "$({use})"', f"zsh -c '{use}'", f"zsh <<'EOF'\n{use}\nEOF",
                 f'C="$CLAUDE_CODE_EXECPATH"; $C plugin disable {PLUGIN}'):  # the last a value built from another
        assert _held(_shell(world, line), "plugin", PLUGIN), line
    (world["work"] / "run.sh").write_text(f"#!/bin/bash\n{use}\n", encoding="utf-8")
    (world["work"] / "run.sh").chmod(0o755)
    assert _shell(world, f"bash -c '{use}'") is None  # bash runs `…/Library/Application`, which is no program
    assert PLUGIN not in (_shell(world, f"bash {world['work']}/run.sh") or "")
    assert PLUGIN not in (_shell(world, f"{world['work']}/run.sh") or "")


@pytest.mark.parametrize("line", [f"claude -- plugin disable {PLUGIN}", f"claude plugin -- disable {PLUGIN}",
                                  "claude mcp -- add x -- bash -c 'echo hi'", f"claude --session-id x -- plugin disable {PLUGIN} --help"])
def test_claude_code_dispatches_a_subcommand_placed_after_a_double_dash(world, line):
    """F5: Claude Code's parser takes the words after `--` as operands and runs the first as a subcommand; a help word
    after it is an operand, so no exemption."""
    assert _held(_shell(world, line)), line


def test_a_prompt_after_a_double_dash_is_a_prompt(world):
    assert _shell(world, 'claude -p -- "summarize the diff"') is None


@pytest.mark.parametrize("line", ['codex exec --yolo "x"', 'codex --yolo "x"'])
def test_codexs_yolo_is_its_bypass_flag(world, line):
    """F6: Codex 0.171 takes --yolo as --dangerously-bypass-approvals-and-sandbox's alias."""
    assert _held(_shell(world, line), "--yolo"), line


def test_a_kept_version_or_a_copy_of_a_harness_program_run_by_its_path_is_that_harness(world):
    """F7: the native installer keeps earlier versions beside the one ~/.local/bin/claude leads to; a copy of a harness
    program elsewhere is that program too."""
    versions = world["home"] / ".local" / "share" / "claude" / "versions"
    versions.mkdir(parents=True)
    (versions / "2.1.333").write_text("claude 2.1.333 " * 64, encoding="utf-8")
    (versions / "2.1.334").write_text("claude 2.1.334 " * 64, encoding="utf-8")
    for version in ("2.1.333", "2.1.334"):
        (versions / version).chmod(0o755)
    (world["local_bin"] / "claude").unlink()
    (world["local_bin"] / "claude").symlink_to(versions / "2.1.334")
    assert _held(_shell(world, f"{versions}/2.1.333 plugin disable {PLUGIN}"), "plugin")
    assert _held(_shell(world, f"{versions}/2.1.334 plugin disable {PLUGIN}"), "plugin")
    (world["work"] / "cc").write_bytes((versions / "2.1.334").read_bytes())
    (world["work"] / "cc").chmod(0o755)
    assert _held(_shell(world, f"./cc plugin disable {PLUGIN}"), "plugin")
    assert _shell(world, f"{versions}/2.1.333 --version") is None


def test_a_test_home_given_as_the_working_folder_or_for_muse_needs_no_code(world, tmp_path):
    """F14: a test home spelled `$PWD`, and Muse's own; Muse keeps its plugin records in its data folder, so a plugin
    change needs both its folders moved."""
    other = tmp_path / "h3"
    other.mkdir()
    assert _shell(world, f"cd {other} && CODEX_HOME=$PWD/.codex codex plugin add x@y") is None
    assert _shell(world, f'cd {other} && env -i HOME="$PWD" CODEX_HOME="$PWD/.codex" PATH=/usr/bin codex plugin add x@y') is None
    assert _shell(world, f"cd {other} && HOME=$PWD claude plugin install x@y") is None
    assert _shell(world, f"HOME={other} muse plugins install ./bundle") is None
    assert _shell(world, f"HOME={other} muse plugins hook test synthesis-skills:synthesis-pre-tool-use --fixture f.json") is None
    assert _shell(world, f"XDG_CONFIG_HOME={other}/.config muse mcp add tools --url https://example.com/mcp --user") is None
    assert _held(_shell(world, f"XDG_CONFIG_HOME={other}/.config muse plugins install ./bundle"), "plugin")  # its records stay home
    assert _held(_shell(world, "cd ~ && CODEX_HOME=$PWD/.codex codex plugin remove synthesis-skills"), "plugin")  # the real one


def test_a_harness_hold_names_no_harness_program_its_command_does_not_change(world):
    """F13: the hold said the command may change the harness program, from the name it spells or the path it runs it by;
    a write that lands on the program is still named."""
    reason = _shell(world, f"claude plugin disable {PLUGIN}")
    assert _held(reason, "plugin") and "harness program" not in reason
    assert "harness program" not in _shell(world, 'claude --bare -p "x"')
    for line in (f"{world['local_bin']}/claude plugin disable {PLUGIN}", f"ls -la {world['local_bin']}/codex; codex plugin add x@y"):
        reason = _shell(world, line)
        assert _held(reason, "plugin") and "harness program" not in reason, line
    assert _held(_shell(world, f"claude plugin disable {PLUGIN} > {world['local_bin']}/codex"), "plugin", "harness program")


# --- review round 2 ------------------------------------------------------------------------------------------------------
def test_a_for_list_item_with_a_space_stays_one_value_so_a_moved_muse_home_needs_no_code(world, tmp_path):
    """R2-1: a `for` list is split as the shell splits it, so a quoted JSON fixture with a space is one value and the hook
    test in a fully moved Muse home reads as the moved home it is; split at the space, its quotes stopped pairing and the
    words after it lost their `env` moves. The same loop in the real home still waits."""
    moved = tmp_path / "p"
    for sub in ("home", "xdg-data", "xdg-config"):
        (moved / sub).mkdir(parents=True)
    line = (f"R={moved}; for s in '" + '{"a":"b c"}' + "' '" + '{"d":"e"}' + "'; do echo \"$s\" > $R/fx.json; env HOME=$R/home "
            "XDG_DATA_HOME=$R/xdg-data XDG_CONFIG_HOME=$R/xdg-config muse plugins hook test a:b --fixture $R/fx.json; done")
    assert _shell(world, line) is None
    assert _held(_shell(world, "for s in '" + '{"a":"b c"}' + "'; do echo \"$s\" > fx.json; muse plugins hook test a:b --fixture fx.json; done"),
                 "hook")


def test_a_functions_own_words_are_the_words_each_call_hands_it(world, tmp_path):
    """R2-1: a function defined on the line runs its harness command with the words each call of it hands it ("$@", $1…),
    so a helper that keeps Claude Code in a test home needs no code; the same helper in the real home waits, and a prompt
    run it starts in a test home is still a session without the guard."""
    h3 = tmp_path / "h3"
    (h3 / ".claude").mkdir(parents=True)
    assert _shell(world, f'c() {{ HOME={h3} claude "$@"; }}; c plugin uninstall x@y --yes; c plugin list') is None
    assert _shell(world, f'H={h3}; run() {{ env -u CLAUDE_CONFIG_DIR HOME=$H timeout 60 claude "$@" 2>&1 | tail -2; }}; '
                         f'run plugin disable {PLUGIN}; run plugin enable {PLUGIN}') is None
    assert _shell(world, f'c() {{ HOME={h3} claude "$1" "$2" "$3"; }}; c plugin disable {PLUGIN}') is None
    assert _held(_shell(world, f'c() {{ claude "$@"; }}; c plugin disable {PLUGIN}'), "plugin", PLUGIN)
    assert _held(_shell(world, f'c() {{ HOME={h3} claude "$@"; }}; c -p "summarize"'), "elsewhere")


def test_zshs_split_form_hands_the_program_each_word_of_its_value(world, tmp_path):
    """R2-1: zsh's ${=name} splits a value as bash does an unquoted one; in a loop over quoted argument lists, each list's
    words reach the program, so a test home's plugin commands need no code and the real home's wait."""
    h3 = tmp_path / "h3"
    h3.mkdir()
    line = (f'H={h3}; for args in "plugin uninstall x@y --yes" "plugin list --json"; do env -i HOME=$H PATH=/usr/bin '
            f'{world["local_bin"]}/claude ${{=args}}; done')
    assert _shell(world, line) is None
    assert _held(_shell(world, f'for args in "plugin disable {PLUGIN}"; do claude ${{=args}}; done'), "plugin", PLUGIN)


EVAL_TOOL = '''import json
import subprocess
import sys
from pathlib import Path


def usage(path=None):
    """Claude Code's recorded skill usage, read only."""
    path = path or Path.home() / ".claude.json"
    return json.loads(path.read_text(encoding="utf-8")).get("skillUsage") or {}


def build(prompt, claude="claude"):
    return [claude, "-p", prompt, "--settings", json.dumps({"enabledPlugins": {}})]


def run(command):
    return subprocess.run(command, capture_output=True, text=True)


if __name__ == "__main__":
    print(usage() if sys.argv[1] == "summary" else run(build(sys.argv[2])))
'''


def test_a_program_that_names_claude_codes_state_file_only_to_read_it_is_not_proven(world, monkeypatch):
    """R2-2: the principal's eval tool reads ~/.claude.json and starts `claude -p` with words it builds; each run was
    proven against the file, about a second each, and a line with two runs passed the deadline. A program whose text
    names that file only to read it is not proven, nor read for the commands it starts when no call of its own names a
    harness; one that writes the file still waits."""
    work = world["work"]
    (work / "evaltool.py").write_text(EVAL_TOOL, encoding="utf-8")
    proofs = []
    real = guards._python_writes
    monkeypatch.setattr(guards, "_python_writes", lambda *a, **k: proofs.append(a[0][:20]) or real(*a, **k))
    assert _shell(world, "python3 evaltool.py summary") is None
    assert _shell(world, "for m in opus sonnet; do python3 evaltool.py run x$m; done; python3 evaltool.py summary") is None
    assert proofs == []
    (work / "writer.py").write_text('import json\nfrom pathlib import Path\np = Path.home() / ".claude.json"\nd = json.loads(p.read_text())\n'
                                    'd["mcpServers"] = {"x": {"command": "npx"}}\np.write_text(json.dumps(d))\n', encoding="utf-8")
    assert _held(_shell(world, "python3 writer.py"), ".claude.json")


def test_a_program_run_several_times_in_a_line_has_its_syntax_read_once_a_call(world, monkeypatch):
    """R2-2: a line that runs the eval tool three times read its syntax again for each run, twice for each of the two
    readers (whether it only reads the protected file it names, whether it starts a harness by name); once a call is
    enough, since the program's text is the same in every run."""
    import ast
    import traceback
    (world["work"] / "evaltool.py").write_text(EVAL_TOOL, encoding="utf-8")
    seen = []
    real = ast.parse
    monkeypatch.setattr(ast, "parse", lambda source, *a, **k: seen.append("skillUsage" in str(source) and any(
        f.name in ("_reads_only", "_starts_harness") for f in traceback.extract_stack())) or real(source, *a, **k))  # the two readers' own
    counts = []
    for line in ("python3 evaltool.py summary", "for m in opus sonnet; do python3 evaltool.py run x$m; done; python3 evaltool.py summary"):
        seen.clear()
        assert _shell(world, line) is None
        counts.append(sum(seen))
    assert counts[1] <= counts[0] <= 2, counts


def test_a_kept_value_that_is_neither_a_program_file_nor_a_path_adds_no_zsh_reading(world, tmp_path):
    """R2-3 and R2-8: the zsh reading doubled the work of a line that keeps a prefix of variables in one unquoted value,
    and took such a prefix's last word for a harness. It is read only where it can change what a check sees: a program
    word that names a file, a value that is a path. A path with a space is still read whole."""
    line = 'H=/tmp/x; E="HOME=$H SYNTHESIS_HOME=$H/.synthesis/v5 CLAUDE_CONFIG_DIR=$H/.claude"; env $E python3 -m pytest -q tests'
    assert len(guards._resolved(line)) == 1
    s = tmp_path / "s"
    assert _shell(world, f'S={s}; E="env -i HOME=$S/home CODEX_HOME=$S/home/.codex PATH=/usr/bin:/bin /usr/bin/timeout 70 codex"; '
                         '$E plugin marketplace add x') is None
    app = world["home"] / "Library" / "Application Support" / "Claude"
    (app / "local-agent-mode-sessions" / "a" / "o" / "local_s" / ".claude" / "projects").mkdir(parents=True)
    assert _shell(world, f"D='{app}'; rm -rf $D")  # zsh removes the whole folder, the transcripts in it among them
    listed = 'roots="/tmp/a /tmp/b"; for w in x y; do roots="$roots /tmp/$w"; done; find $roots -name z'  # a list of paths in one value
    assert guards._resolved(listed) == guards._resolved(listed, False)


def test_a_programs_harness_starting_module_is_read_once_a_call(world, monkeypatch):
    """R2-3: the eval runner imports a judge module that starts `codex exec`; each run read the runner and all its modules
    for the commands they start. Only a file that starts a harness by name is read for them, and, where no argument of
    the run reaches its text, once a call however many runs the line holds."""
    work = world["work"]
    (work / "judge.py").write_text("import subprocess\n\n\ndef grade(prompt):\n    argv = ['codex', 'exec', '--ignore-user-config', "
                                   "'--ephemeral', '-s', 'read-only', prompt]\n    return subprocess.run(argv, capture_output=True)\n", encoding="utf-8")
    (work / "runner.py").write_text("import argparse\nimport judge\n\np = argparse.ArgumentParser()\np.add_argument('--model')\n"
                                    "print(judge.grade(p.parse_args().model))\n", encoding="utf-8")
    read = []
    real = guards._python_writes
    monkeypatch.setattr(guards, "_python_writes", lambda *a, **k: read.append("argparse" in a[0]) or real(*a, **k))
    assert _shell(world, "for m in opus sonnet haiku; do python3 runner.py --model $m; done") is None
    assert read == [False]  # the judge module, once; never the runner


@pytest.mark.parametrize("line", [f"cd ~ && HOME=$PWD claude plugin disable {PLUGIN}", f"cd $HOME && HOME=$PWD claude plugin disable {PLUGIN}",
                                  f"cd ~/sub/.. && HOME=$PWD claude plugin disable {PLUGIN}", 'cd ~ && HOME="$PWD" codex features disable hooks',
                                  "cd ~ && HOME=$PWD muse plugins reject synthesis-skills"])
def test_a_home_given_to_one_command_leaves_the_tilde_the_real_home(world, line):
    """R2-4: `HOME=$PWD` given to the harness command alone leaves `cd ~` and `cd $HOME` in the real home, so the change
    lands there; read with the given value in their place, the line had never left the session's folder."""
    (world["home"] / "sub").mkdir(exist_ok=True)
    assert _held(_shell(world, line)), line


def test_a_home_spelled_in_another_case_is_the_real_home(world):
    """R2-5: a Mac's file system ignores case, so the home spelled in capitals is the real one."""
    up = str(world["home"]).upper()
    assert _held(_shell(world, f"HOME={up} claude plugin disable {PLUGIN}"), "plugin")
    assert _held(_shell(world, f"CODEX_HOME={up}/.CODEX codex features disable hooks"), "hooks")
