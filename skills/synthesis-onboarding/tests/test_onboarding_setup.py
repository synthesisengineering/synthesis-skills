"""setup.py: the plugin in each harness with its own commands, Codex's settings, the runtime,
prompts that reach the terminal, and uninstall. Every harness here is a fake CLI that logs."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import setup

PLUGIN_ID = "synthesis-skills@synthesis-engineering"


@pytest.fixture(autouse=True)
def the_principal_approves_each_change_of_the_runtime(monkeypatch):
    """A setup run over an installed runtime spends the principal's code inside install itself (review round 4 of 5.23.1,
    Q4), which tests/test_runtime_boundary.py holds to; these tests are about setup's other steps, so it is given (the
    check install bound when it loaded: review round 2 of 22.18, K1)."""
    monkeypatch.setattr(setup.install, "_approve", lambda *args, **kwargs: None)


def fake_cli(tmp_path, name, responses):
    """A CLI that logs its argv and prints the first response whose key prefixes its arguments."""
    log, data = tmp_path / f"{name}.log", tmp_path / f"{name}.json"
    data.write_text(json.dumps(responses))
    script = tmp_path / "bin" / name
    script.parent.mkdir(exist_ok=True)
    script.write_text(f"""#!{sys.executable}
import json, sys
args = " ".join(sys.argv[1:])
open({str(log)!r}, "a").write(args + "\\n")
for key, (code, out) in json.load(open({str(data)!r})).items():
    if args.startswith(key):
        sys.stdout.write(out if isinstance(out, str) else json.dumps(out))
        sys.exit(code)
""")
    script.chmod(0o755)
    return str(script), log


def calls(log):
    return log.read_text().splitlines() if log.exists() else []


# ---- each harness's commands ----------------------------------------------------

def test_claude_update_refreshes_the_marketplace_then_the_plugin(tmp_path, monkeypatch):
    listing = [{"id": PLUGIN_ID, "version": "5.0.0", "enabled": True, "installPath": str(tmp_path)}]
    binary, log = fake_cli(tmp_path, "claude", {"plugin list": (0, listing), "plugin": (0, "")})
    monkeypatch.setattr(setup, "configured_ref", lambda client: "stable")
    assert "claude: updated synthesis-skills 5.0.0" == setup.install_plugin("claude", binary)
    assert calls(log)[1:3] == ["plugin marketplace update synthesis-engineering", f"plugin update {PLUGIN_ID}"]


def test_the_marketplace_read_is_the_one_of_the_claude_folder_setup_installs_into(tmp_path, monkeypatch):
    """C2: a seat signed in to another Claude account runs from a folder of its own, and setup installs into it with
    CLAUDE_CONFIG_DIR naming it; the ref its marketplace tracks is that folder's, never ~/.claude's."""
    def marketplace(folder, ref):
        known = folder / "plugins" / "known_marketplaces.json"
        known.parent.mkdir(parents=True)
        known.write_text(json.dumps({setup.MARKETPLACE: {"source": {"repo": setup.SOURCE, "ref": ref}}}))
    marketplace(Path.home() / ".claude", "stable")
    marketplace(tmp_path / ".claude-team", "v5.0.0")
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    assert setup.configured_ref("claude") == "stable"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / ".claude-team"))
    assert setup.configured_ref("claude") == "v5.0.0"


def test_codex_update_upgrades_the_snapshot_before_adding(tmp_path, monkeypatch):
    listing = {"installed": [{"pluginId": PLUGIN_ID, "name": "synthesis-skills", "version": "5.0.0",
                              "marketplaceName": "synthesis-engineering", "enabled": True}]}
    binary, log = fake_cli(tmp_path, "codex", {"plugin list": (0, listing), "plugin": (0, "{}")})
    monkeypatch.setattr(setup, "configured_ref", lambda client: "stable")
    setup.install_plugin("codex", binary)
    assert calls(log)[1:3] == ["plugin marketplace upgrade synthesis-engineering --json", f"plugin add {PLUGIN_ID}"]


def test_a_new_install_adds_the_marketplace_on_stable(tmp_path, monkeypatch):
    binary, log = fake_cli(tmp_path, "claude", {"plugin list": (0, []), "plugin": (0, "")})
    monkeypatch.setattr(setup, "configured_ref", lambda client: None)
    entries = iter([None, {"version": "5.0.0", "enabled": True}])
    monkeypatch.setattr(setup, "plugin_entry", lambda client, b: next(entries))
    assert setup.install_plugin("claude", binary).startswith("claude: installed synthesis-skills 5.0.0")
    assert calls(log) == ["plugin marketplace add synthesisengineering/synthesis-skills@stable",
                          f"plugin install {PLUGIN_ID}"]


def test_a_marketplace_on_another_ref_is_removed_and_added_again(tmp_path, monkeypatch):
    binary, log = fake_cli(tmp_path, "codex", {"plugin": (0, "{}")})
    monkeypatch.setattr(setup, "configured_ref", lambda client: "stable")
    monkeypatch.setattr(setup, "plugin_entry", lambda client, b: {"version": "5.0.0", "enabled": True})
    assert "moved to v5.0.0" in setup.install_plugin("codex", binary, ref="v5.0.0")
    assert calls(log) == ["plugin marketplace remove synthesis-engineering",
                          "plugin marketplace add synthesisengineering/synthesis-skills --ref v5.0.0 --json",
                          f"plugin add {PLUGIN_ID}"]


def test_an_already_added_marketplace_is_re_added(tmp_path, monkeypatch):
    binary, log = fake_cli(tmp_path, "claude", {"plugin marketplace add": (1, "marketplace already exists"),
                                                "plugin": (0, "")})
    monkeypatch.setattr(setup, "configured_ref", lambda client: None)
    entries = iter([None, {"version": "5.0.0", "enabled": True}])
    monkeypatch.setattr(setup, "plugin_entry", lambda client, b: next(entries))
    with pytest.raises(setup.SetupError):  # the fake keeps refusing the add, so the retry fails loudly
        setup.install_plugin("claude", binary)
    assert calls(log)[:3] == ["plugin marketplace add synthesisengineering/synthesis-skills@stable",
                              "plugin marketplace remove synthesis-engineering",
                              "plugin marketplace add synthesisengineering/synthesis-skills@stable"]


def test_without_an_explicit_ref_an_install_on_another_channel_is_never_moved(tmp_path, monkeypatch):
    binary, log = fake_cli(tmp_path, "claude", {"plugin": (0, "")})
    monkeypatch.setattr(setup, "configured_ref", lambda client: "main")
    monkeypatch.setattr(setup, "plugin_entry", lambda client, b: {"version": "5.2.0", "enabled": True})
    setup.install_plugin("claude", binary)
    assert not any("remove" in c or "add" in c for c in calls(log))


def test_plugin_list_shapes_and_text_output(tmp_path):
    claude_list, _ = fake_cli(tmp_path, "claude", {"plugin list": (0, {"plugins": [{"id": PLUGIN_ID, "version": "5"}]})})
    assert setup.plugin_entry("claude", claude_list)["version"] == "5"
    codex_text, _ = fake_cli(tmp_path, "codex", {"plugin list": (0, "synthesis-skills (enabled)\n")})
    with pytest.raises(setup.SetupError, match="no plugin list"):
        setup.plugin_entry("codex", codex_text)


CODEX_ENTRY = {"pluginId": PLUGIN_ID, "name": "synthesis-skills", "version": "5.0.0", "marketplaceName": "synthesis-engineering", "enabled": True}
LIMITED, WHOLE = "plugin list --json -m synthesis-engineering", "plugin list --json"
EMPTY = {"installed": [], "available": []}


def test_codex_is_asked_for_the_plugins_marketplace_first(tmp_path):
    """Codex's whole listing fetches its remote catalog again when its copy is over three hours old (52 s on
    2026-11-13, against the 60 this command had). Asked for one marketplace it fetches none, so an update, which is
    every release, never waits on the catalog."""
    binary, log = fake_cli(tmp_path, "codex", {LIMITED: (0, {"installed": [CODEX_ENTRY], "available": []}), "plugin list": (0, {"installed": []})})
    assert setup.plugin_entry("codex", binary)["version"] == "5.0.0"
    assert calls(log) == [LIMITED]


def test_absent_is_said_only_from_the_whole_listing(tmp_path):
    binary, log = fake_cli(tmp_path, "codex", {"plugin list": (0, EMPTY)})
    assert setup.plugin_entry("codex", binary) is None
    assert calls(log) == [LIMITED, WHOLE]


def test_a_plugin_installed_from_another_marketplace_is_not_installed_a_second_time(tmp_path, monkeypatch, capsys):
    """A review, 2026-11-13: asked for its own marketplace alone, the installer called a plugin installed from a
    fork absent, and its plan was to add a second copy beside it. It refuses and names the copy; uninstall removes
    the copy that is there, by the name the listing gives it."""
    fork = {**CODEX_ENTRY, "pluginId": "synthesis-skills@a-fork", "marketplaceName": "a-fork"}
    binary, log = fake_cli(tmp_path, "codex", {LIMITED: (0, EMPTY), "plugin list": (0, {"installed": [fork]}), "plugin": (0, "{}")})
    assert setup.plugin_entry("codex", binary)["id"] == "synthesis-skills@a-fork"
    monkeypatch.setattr(setup, "configured_ref", lambda client: None)
    with pytest.raises(setup.SetupError, match="synthesis-skills@a-fork") as refused:
        setup.install_plugin("codex", binary)
    assert "codex plugin remove synthesis-skills@a-fork" in str(refused.value)
    assert calls(log) == [LIMITED, WHOLE] * 2                                    # no marketplace added, no plugin added
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: binary if name == "codex" else None)
    setup.install.install(setup.REPO)
    assert setup.main(["uninstall", "--clients", "codex"]) == 0
    assert "plugin remove synthesis-skills@a-fork --json" in calls(log) and "codex: removed" in capsys.readouterr().out


def test_a_codex_that_does_not_know_the_option_is_asked_for_the_whole_listing(tmp_path):
    binary, log = fake_cli(tmp_path, "codex", {"plugin list --json -m": (2, "error: unexpected argument '-m' found"),
                                               "plugin list": (0, {"installed": [CODEX_ENTRY]})})
    assert setup.plugin_entry("codex", binary)["version"] == "5.0.0"
    assert calls(log) == [LIMITED, WHOLE]


def test_a_listing_that_does_not_answer_stops_the_install_and_is_not_asked_again(tmp_path, monkeypatch):
    """A listing past its limit says nothing: the whole listing, the one that fetches, is not started after it."""
    binary, log = fake_cli(tmp_path, "codex", {"plugin list": (0, {"installed": [CODEX_ENTRY]})})
    script = Path(binary)
    script.write_text(script.read_text().replace("import json, sys\n", "import json, sys, time\n", 1).replace(
        "for key, (code, out) in", "if '-m' in sys.argv:\n    time.sleep(30)\nfor key, (code, out) in", 1))
    monkeypatch.setattr(setup, "LIST_TIMEOUT", 1)
    with pytest.raises(setup.SetupError, match="did not answer within 1 s"):
        setup.plugin_entry("codex", binary)
    assert calls(log) == [LIMITED]


def test_a_listing_that_fails_is_reported_with_what_the_harness_said(tmp_path):
    binary, _ = fake_cli(tmp_path, "codex", {"plugin list": (1, "error: marketplace snapshot is missing")})
    with pytest.raises(setup.SetupError, match="no plugin list.*marketplace snapshot is missing"):
        setup.plugin_entry("codex", binary)


def test_claude_is_asked_as_before(tmp_path):
    binary, log = fake_cli(tmp_path, "claude", {"plugin list": (0, [{"id": PLUGIN_ID, "version": "5"}])})
    assert setup.plugin_entry("claude", binary)["version"] == "5"
    assert calls(log) == ["plugin list --json"]


def test_a_disabled_plugin_is_reported_not_silently_enabled(tmp_path, monkeypatch):
    binary, log = fake_cli(tmp_path, "claude", {"plugin": (0, "")})
    monkeypatch.setattr(setup, "configured_ref", lambda client: "stable")
    monkeypatch.setattr(setup, "plugin_entry", lambda client, b: {"version": "5.0.0", "enabled": False})
    assert "disabled" in setup.install_plugin("claude", binary)
    assert not any("enable" in c for c in calls(log))


def test_absent_harnesses_are_skipped_without_failing(monkeypatch):
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: None)
    lines, failed = setup.setup_plugins(["claude", "codex", "muse"], "", False)
    assert not failed and all("not found on this Mac; skipped" in line for line in lines)


def test_dry_run_runs_no_harness_command(tmp_path, monkeypatch):
    binary, log = fake_cli(tmp_path, "claude", {"plugin": (0, "")})
    monkeypatch.setattr(setup, "configured_ref", lambda client: None)
    monkeypatch.setattr(setup, "plugin_entry", lambda client, b: None)
    assert setup.install_plugin("claude", binary, dry_run=True).startswith("claude: would run")
    assert calls(log) == []


# ---- Muse: a local bundle with an absolute recorded path, then update -------------

MUSE_HELP = "usage: muse plugins <command>\n\nCommands:\n  install <path>\n  list [--json]\n  update <id>\n"


def _repo(tmp_path):
    repo = tmp_path / "source"
    (repo / "skills" / "demo").mkdir(parents=True)
    (repo / "skills" / "demo" / "SKILL.md").write_text("---\nname: demo\n---\n")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "x"], check=True)
    return repo


def _muse_report(status):
    name = setup.PLUGIN
    hooks = json.loads((setup.REPO / ".muse-plugin" / "plugin.json").read_text())["capabilities"]["hooks"]
    return {"record": {"id": name, "enabled": True}, "valid": True, "active": True,
            "plugin": {"capabilities": {"hooks": hooks}},
            "runtime_capabilities": [{"candidate": {"kind": "hook", "capability_id": h["id"], "plugin_id": name},
                                      "status": status} for h in reversed(hooks)]}


def test_muse_first_install_stages_a_bundle_and_later_runs_update(tmp_path, monkeypatch):
    repo, bundle = _repo(tmp_path), setup.install._home() / "muse-bundle"
    binary, log = fake_cli(tmp_path, "muse", {"plugins --help": (0, MUSE_HELP),
                                              "plugins list": (0, {"plugins": []}),
                                              "plugins inspect": (0, _muse_report("review_needed")), "plugins": (0, "{}")})
    result = setup.install_muse(binary, repo)
    assert "installed" in result and "/plugins" in result and "Runtime" in result and "new Muse session" in result
    assert (bundle / "skills" / "demo" / "SKILL.md").is_file() and bundle.is_absolute()
    assert calls(log)[-2:] == [f"plugins install {bundle} --json", "plugins inspect synthesis-skills --json"]
    record = {"plugins": [{"record": {"id": "synthesis-skills", "source": {"path": str(bundle)}}}]}
    fake_cli(tmp_path, "muse", {"plugins --help": (0, MUSE_HELP), "plugins list": (0, record),
                                "plugins inspect": (0, _muse_report("trusted_enabled")), "plugins": (0, "{}")})
    (repo / "skills" / "demo" / "SKILL.md").write_text("---\nname: demo\nchanged\n---\n")
    subprocess.run(["git", "-C", str(repo), "commit", "-qam", "y"], check=True)
    result = setup.install_muse(binary, repo)
    assert "updated" in result and "all 4 hooks approved and enabled" in result and "plugins approve" not in result
    assert calls(log)[-2:] == ["plugins update synthesis-skills --json", "plugins inspect synthesis-skills --json"]
    assert not any(line.startswith("plugins approve") for line in calls(log))
    assert "changed" in (bundle / "skills" / "demo" / "SKILL.md").read_text()
    fake_cli(tmp_path, "muse", {"plugins --help": (0, MUSE_HELP), "plugins list": (0, record),
                                "plugins inspect": (0, _muse_report("modified")), "plugins": (0, "{}")})
    result = setup.install_muse(binary, repo)
    assert "updated" in result and "/plugins" in result and "Runtime" in result and "new Muse session" in result
    assert "approved and enabled" not in result and not any(line.startswith("plugins approve") for line in calls(log))


@pytest.mark.parametrize("problem", ["wrong", "disabled", "failed", "unreadable", "partial", "invalid"])
def test_setup_does_not_guess_muse_trust_or_request_an_approval_on_failed_inspection(tmp_path, problem):
    report = _muse_report("trusted_enabled")
    if problem == "wrong":
        report["record"]["id"] = "other"
    if problem == "disabled":
        report["record"]["enabled"] = False
    if problem == "partial":
        report["runtime_capabilities"].pop()
    if problem == "invalid":
        report["valid"] = False
    binary, log = fake_cli(tmp_path, "muse", {"plugins --help": (0, MUSE_HELP), "plugins list": (0, {"plugins": []}),
                                              "plugins inspect": (int(problem == "failed"), "?" if problem == "unreadable" else report),
                                              "plugins": (0, "{}")})
    result = setup.install_muse(binary, _repo(tmp_path))
    assert "synthesis doctor" in result and "approved" not in result and "plugins approve" not in result
    assert not any(line.startswith("plugins approve") for line in calls(log))


def test_muse_without_plugin_commands_is_refused_before_staging(tmp_path):
    binary, log = fake_cli(tmp_path, "muse", {"plugins --help": (0, "usage: muse [COMMAND]\nCommands:\n  exec\n")})
    with pytest.raises(setup.SetupError, match="lacks list, install or update"):
        setup.install_muse(binary, _repo(tmp_path))
    assert not (setup.install._home() / "muse-bundle").exists()


def test_muse_record_from_a_foreign_or_relative_path_is_refused(tmp_path):
    for path, message in (("relative/bundle", "not absolute"), ("/opt/elsewhere", "does not own")):
        record = {"plugins": [{"record": {"id": "synthesis-skills", "source": {"path": path}}}]}
        binary, _ = fake_cli(tmp_path, "muse", {"plugins --help": (0, MUSE_HELP), "plugins list": (0, record)})
        with pytest.raises(setup.SetupError, match=message):
            setup.install_muse(binary, _repo(tmp_path) if not (tmp_path / "source").exists() else tmp_path / "source")


def test_an_unreadable_muse_inventory_is_not_taken_for_absence(tmp_path):
    binary, _ = fake_cli(tmp_path, "muse", {"plugins --help": (0, MUSE_HELP), "plugins list": (0, "garbage")})
    with pytest.raises(setup.SetupError, match="unreadable"):
        setup.install_muse(binary, tmp_path)


# ---- Codex settings ----------------------------------------------------------

def test_overlay_sets_only_the_owned_keys():
    text = 'model = "gpt-6"\n\n[features]\njs_repl = true\n\n[mcp_servers.x]\ncommand = "y"\n'
    new, notes = setup.codex_overlay(text)
    config = setup.doctor.read_toml(new)
    assert config["features"] == {"js_repl": True, "hooks": True}
    assert config["project_doc_max_bytes"] == 98304 and config["project_doc_fallback_filenames"].startswith("[")
    assert config["model"] == "gpt-6" and config["mcp_servers"]["x"]["command"] == "y"
    assert setup.HOOKS_BEGIN in new and setup.BOARD_BEGIN in new and len(notes) == 6 and "state/requests" in notes[5]
    assert config["default_permissions"] == "synthesis" and config["permissions"]["synthesis"] == {
        "extends": ":workspace", "filesystem": {str(folder): access for folder, access in setup.sandbox.codex_rules()
                                                if access == "write"}}  # the read-only rules are the sandbox step's
    assert setup.codex_overlay(new) == (new, [])  # a rerun changes nothing


def test_overlay_keeps_an_explicit_hooks_false_and_says_guards_will_not_run():
    new, notes = setup.codex_overlay("project_doc_max_bytes = 120000\nproject_doc_fallback_filenames = [\"CLAUDE.md\"]\n"
                                     "[features]\nhooks = false\n")
    assert "hooks = false" in new and "hooks = true" not in new
    assert notes[0] == "kept [features] hooks = false, so no synthesis guard runs in Codex"
    assert len(notes) == 4 and "synthesis board" in notes[1] and "synthesis outbox" in notes[2] and "state/requests" in notes[3]


def test_overlay_raises_a_low_instruction_limit_and_adds_a_features_table():
    new, _ = setup.codex_overlay("project_doc_max_bytes = 32768 # mine\n")
    config = setup.doctor.read_toml(new)
    assert config["project_doc_max_bytes"] == 98304 and config["features"]["hooks"] is True


def test_overlay_reports_a_fallback_list_without_claude_md_but_leaves_it():
    new, notes = setup.codex_overlay('project_doc_fallback_filenames = ["README.md"]\n')
    assert '["README.md"]' in new and any("lacks CLAUDE.md" in n for n in notes)


def test_an_ordinary_install_leaves_codex_unsealed_and_the_sandbox_step_seals_it():
    """5.25.0's integration: the profile's read-only rules (the approval records among them) are the Codex half of the
    sandbox's rollout, which the design note starts by testing whether Codex runs its hooks inside its sandbox. Every
    release's install runs this overlay, so it writes them only when `setup.py sandbox`, the principal's own step, asks."""
    keep = 'project_doc_max_bytes = 98304\nproject_doc_fallback_filenames = ["CLAUDE.md"]\n[features]\nhooks = true\n'
    sealed = json.dumps(str(setup.paths.approvals()))
    plain, notes = setup.codex_overlay(keep)
    assert sealed not in plain and not any("read-only" in n for n in notes)
    new, notes = setup.codex_overlay(keep, seal=True)
    assert f'{sealed} = "read"' in new and any("read-only to Codex" in n for n in notes)
    assert setup.codex_overlay(new, seal=True) == (new, [])  # a rerun changes nothing


def test_a_plugin_run_leaves_codexs_profile_unsealed_and_only_the_sandbox_command_seals_it(tmp_path, monkeypatch, capsys):
    """Review round 1 of 5.25.0, finding 1: `main` staged the sandbox on every plugin or full run, and the staging sealed
    Codex's profile, so the overlay's own opt-in never held. Run through `main`, as a release's install runs it."""
    codex, _ = fake_cli(tmp_path, "codex", {"--version": (0, "codex-cli 0.166.0")})
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex-home"))
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: codex if name == "codex" else None)
    monkeypatch.setattr(setup, "install_plugin", lambda *a, **k: "codex: plugin installed")  # the harness's own commands
    monkeypatch.setattr(setup, "install_runtime", lambda *a, **k: ["synthesis runtime: installed"])
    monkeypatch.setattr(setup, "first_config", lambda *a, **k: [])
    monkeypatch.setattr(setup, "codex_hooks", lambda *a, **k: ["codex hooks: declared"])  # tested where it lives, with
    monkeypatch.setattr(setup, "guard_folder", lambda *a, **k: setup.REPO)                 # the listing it reads
    sealed, config = json.dumps(str(setup.paths.approvals())), setup.paths.codex_home() / "config.toml"
    for command in (["plugin"], ["all"]):
        assert setup.main(command + ["--clients", "codex", "--no-input"]) == 0
        text = config.read_text(encoding="utf-8")
        assert sealed not in text and '= "read"' not in text, command
        assert json.dumps(str(setup.paths.board())) in text  # its ordinary grants are there
        out = capsys.readouterr().out
        assert "read-only" not in out and "sudo" not in out, command  # nor the commands that install the two files (round 2)
    assert setup.sandbox.staged("codex").is_file()  # the administrator file is still staged for him
    assert setup.main(["sandbox", "--clients", "codex"]) == 0
    assert f'{sealed} = "read"' in config.read_text(encoding="utf-8") and "read-only to Codex" in capsys.readouterr().out
    assert setup.main(["plugin", "--clients", "codex", "--no-input"]) == 0
    assert f'{sealed} = "read"' in config.read_text(encoding="utf-8")  # and a later release's install keeps the seal


def test_overlay_grants_the_board_and_the_outbox_through_the_settings_codex_reads():
    """2026-10-30: Codex's sandbox could not write the board, so Codex sessions could not claim or post. Codex reads
    permission profiles unless `sandbox_mode` is set, and then the older [sandbox_workspace_write]. The outbox is
    granted the same way (2026-11-12: a Codex session could not stage a file it attaches). Only those two are
    granted either way: the sealed approvals folder holds approvals and send windows, which no sandboxed agent may write."""
    board, sealed, outbox = setup.paths.board(), setup.paths.approvals(), setup.paths.outbox()
    keep = 'project_doc_max_bytes = 98304\nproject_doc_fallback_filenames = ["CLAUDE.md"]\n[features]\nhooks = true\n'
    mine = 'default_permissions = "mine"\n' + keep + '[permissions.mine]\nextends = ":workspace"\n'
    legacy = 'sandbox_mode = "workspace-write"\n'
    for given, profile, base in (("", "synthesis", ":workspace"),
                                 ('default_permissions = ":read-only"\n', "synthesis", ":read-only"),
                                 (mine, "mine", ":workspace"),
                                 (mine + '[permissions.mine.filesystem]\n"~/cache" = "write"\n', "mine", ":workspace"),
                                 (legacy + keep + '[sandbox_workspace_write]\nwritable_roots = ["/opt/cache"] # mine\n', "", ""),
                                 (legacy + keep + '[sandbox_workspace_write]\nwritable_roots = [\n  "/opt/cache",\n]\n', "", ""),
                                 (legacy + 'sandbox_workspace_write.network_access = true\n' + keep, "", ""),
                                 (legacy + keep, "", "")):
        new, notes = setup.codex_overlay(given if keep in given else given + keep, seal=True)
        config = setup.doctor.read_toml(new)
        assert setup.doctor.check_codex_board(config, board, sealed, outbox).status == "ok", given
        assert [str(folder) in note for folder, note in zip((board, outbox), notes)] == [True, True], notes
        assert len(notes) == (3 if profile else 2) and setup.codex_overlay(new, seal=True) == (new, []), given  # a profile is sealed too
        assert new.count(json.dumps(str(board))) == 1 and new.count(json.dumps(str(outbox))) == 1, given
        if profile:
            assert config["default_permissions"] == profile and config["permissions"][profile]["extends"] == base, given
        else:
            assert "default_permissions" not in config and ("/opt/cache" in new) == ("/opt/cache" in given), given
    for unsandboxed in ('sandbox_mode = "danger-full-access"\n' + keep, 'default_permissions = ":danger-full-access"\n' + keep):
        assert setup.codex_overlay(unsandboxed) == (unsandboxed, []), unsandboxed
    inline = mine + 'filesystem = { "~/x" = "read" }\n'
    new, notes = setup.codex_overlay(inline, seal=True)
    assert new == inline and "form setup does not edit" in notes[0] and str(board) in notes[0]
    assert len(notes) == 3 and "form setup does not edit" in notes[1] and str(outbox) in notes[1]
    assert "form setup does not edit" in notes[2] and "read-only" in notes[2]


def test_an_install_that_granted_the_board_alone_gains_the_outbox_and_writes_the_board_no_second_time():
    """What an earlier setup wrote grants the board and nothing else. The next run adds the outbox to the same
    profile, or the same writable roots, and leaves the board's rule as it is."""
    board, sealed, outbox = setup.paths.board(), setup.paths.approvals(), setup.paths.outbox()
    keep = 'project_doc_max_bytes = 98304\nproject_doc_fallback_filenames = ["CLAUDE.md"]\n[features]\nhooks = true\n'
    profile = ('default_permissions = "synthesis"  # synthesis setup: :workspace plus the board\n\n' + keep
               + f'\n{setup.BOARD_BEGIN}\n[permissions.synthesis]\nextends = ":workspace"\n'
               f'[permissions.synthesis.filesystem]\n{json.dumps(str(board))} = "write"\n{setup.BOARD_END}\n')
    legacy = ('sandbox_mode = "workspace-write"\n' + keep + f'\n{setup.BOARD_BEGIN}\n[sandbox_workspace_write]\n'
              f'writable_roots = [{json.dumps(str(board))}]\n{setup.BOARD_END}\n')
    for earlier in (profile, legacy):
        lacking = setup.doctor.check_codex_board(setup.doctor.read_toml(earlier), board, sealed, outbox)
        assert lacking.status == "fail" and setup.doctor._short(outbox) in lacking.detail, earlier
        new, notes = setup.codex_overlay(earlier)
        assert len(notes) == (2 if earlier is profile else 1) and "synthesis outbox" in notes[0] and str(outbox) in notes[0], notes
        assert new.count(json.dumps(str(board))) == 1 and new.count(json.dumps(str(outbox))) == 1, new
        assert setup.doctor.check_codex_board(setup.doctor.read_toml(new), board, sealed, outbox).status == "ok", new
        assert setup.codex_overlay(new) == (new, [])


def test_a_folder_the_person_granted_themselves_is_not_granted_again():
    board, sealed, outbox = setup.paths.board(), setup.paths.approvals(), setup.paths.outbox()
    mine = ('default_permissions = "mine"\nproject_doc_max_bytes = 98304\nproject_doc_fallback_filenames = ["CLAUDE.md"]\n'
            '[features]\nhooks = true\n[permissions.mine]\nextends = ":workspace"\n[permissions.mine.filesystem]\n'
            f'{json.dumps(str(outbox))} = "write"\n')
    new, notes = setup.codex_overlay(mine)
    assert len(notes) == 2 and "synthesis board" in notes[0] and new.count(json.dumps(str(outbox))) == 1
    assert setup.doctor.check_codex_board(setup.doctor.read_toml(new), board, sealed, outbox).status == "ok"
    assert setup.codex_overlay(new) == (new, [])


def test_claude_keeps_transcripts_ten_years_unless_the_person_chose_a_period(tmp_path, monkeypatch):
    """2026-10-30: Claude Code's 30-day default had been deleting this Mac's transcripts."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    settings = tmp_path / "claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text('{"model": "opus"}')
    assert "would keep" in setup.configure_claude(dry_run=True)[0] and "cleanupPeriodDays" not in settings.read_text()
    assert "3,650 days" in setup.configure_claude()[0]
    assert json.loads(settings.read_text()) == {"model": "opus", "cleanupPeriodDays": 3650}
    assert list((setup.install._home() / "backups").glob("claude-settings.json.*"))
    settings.write_text('{"cleanupPeriodDays": 14}')
    assert setup.configure_claude() == ["claude settings: transcripts kept 14 days, as set"]


def test_a_dry_run_of_codexs_config_says_what_it_would_do_in_the_base_form(tmp_path, monkeypatch):
    """Review round 1 of H1-F6, F6: the dry run put "would" before each note as the real run words it, past tense, so it
    read "would enabled [features] hooks" and "would made ... read-only"; a note that is no action ("lacks CLAUDE.md")
    took a "would" too. A dry run now says what it would do in each verb's base form, and a note of no action as it is."""
    codex = tmp_path / "codex"
    codex.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(codex))
    (codex / "config.toml").write_text('project_doc_max_bytes = 1000\nproject_doc_fallback_filenames = ["README.md"]\n')
    dry = setup.configure_codex(dry_run=True)
    assert "codex config: would raise project_doc_max_bytes from 1,000 to 98,304" in dry, dry
    assert "codex config: would enable [features] hooks" in dry, dry
    assert "codex config: project_doc_fallback_filenames lacks CLAUDE.md (left as you set it)" in dry, dry
    assert not [line for line in dry if re.search(r"\bwould (\w+ed|made|set\b.*lacks|project_doc)", line)], dry
    assert (codex / "config.toml").read_text().startswith("project_doc_max_bytes = 1000\n")  # a dry run writes nothing
    done = setup.configure_codex()
    assert "codex config: raised project_doc_max_bytes from 1,000 to 98,304" in done, done
    assert "codex config: enabled [features] hooks" in done, done
    assert not [line for line in done if "would" in line], done


def test_configure_codex_backs_up_before_writing(tmp_path, monkeypatch):
    codex = tmp_path / "codex"
    codex.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(codex))
    (codex / "config.toml").write_text("[features]\nother = 1\n")
    lines = setup.configure_codex()
    backups = list((setup.install._home() / "backups").glob("codex-config.toml.*"))
    assert len(backups) == 1 and backups[0].read_text() == "[features]\nother = 1\n"
    assert any("backed up" in line for line in lines)
    assert setup.configure_codex() == ["codex config: already set"]
    assert setup.paths.board().is_dir() and setup.paths.outbox().is_dir()  # the sandbox may write inside them, never make them
    assert (setup.paths.home() / "state" / "requests").is_dir()


def test_the_install_reference_and_the_readme_name_the_places_setup_lets_codex_write():
    reference = " ".join((Path(setup.__file__).resolve().parents[1] / "references" / "harness-install.md")
                         .read_text(encoding="utf-8").split())
    readme = " ".join((setup.REPO / "README.md").read_text(encoding="utf-8").split())
    for folder in ("`~/.synthesis/v5/board`", "`~/.synthesis/v5/outbox`"):
        assert folder in reference and folder in readme, folder
    assert "Only the board is granted" not in reference  # the earlier text
    for said in ("stage a file", "`~/.synthesis/v5/approvals` holds approvals and send windows"):
        assert said in reference, said
    granted = reference[reference.index("The places a session keeps its own records in"):]  # each by name, from the one list
    for place in (*(f"`{p}`" for p in setup.paths.WRITABLE), *(f"`~/.synthesis/{p}`" for p in setup.sandbox.WRITABLE_BESIDE)):
        assert place in granted, place
    # and the reference that tells sessions why the board has its own folder no longer calls it the only one granted
    coordination = " ".join((setup.REPO / "skills" / "synthesis-project-management" / "references" / "coordination.md")
                            .read_text(encoding="utf-8").split())
    assert "the one synthesis folder granted there" not in coordination
    assert "`~/.synthesis/v5/outbox/`" in coordination and "`~/.synthesis/v5/approvals/`" in coordination


# ---- the guard's sandbox (design note 22.9, 4.2 and 4.3) ---------------------------------------------------------
# What no agent's shell may write is one list in the runtime (synthesis/sandbox.py). Setup keeps it read-only in the
# Codex profile it already writes, and stages the two administrator files the principal installs with his password:
# setup never installs either, and never writes /Library or /etc.

def test_the_overlay_keeps_what_the_guard_trusts_read_only_to_codexs_sandbox():
    new, notes = setup.codex_overlay("", seal=True)
    config = setup.doctor.read_toml(new)
    assert config["permissions"]["synthesis"]["filesystem"] == {str(p): a for p, a in setup.sandbox.codex_rules()}
    assert setup.sandbox.profile_problems(config) == [] and any("read-only" in n for n in notes)
    assert setup.doctor.check_codex_board(config, setup.paths.board(), setup.paths.approvals(), setup.paths.outbox()).status == "ok"
    assert setup.codex_overlay(new, seal=True) == (new, [])


def test_a_rule_of_the_persons_that_opens_a_sealed_folder_is_named_and_left_as_it_is():
    mine = ('default_permissions = "mine"\nproject_doc_max_bytes = 98304\nproject_doc_fallback_filenames = ["CLAUDE.md"]\n'
            '[features]\nhooks = true\n[permissions.mine]\nextends = ":workspace"\n[permissions.mine.filesystem]\n'
            '"~/.codex" = "write"\n')
    new, notes = setup.codex_overlay(mine, seal=True)
    assert '"~/.codex" = "write"' in new and json.dumps(str(setup.paths.codex_home())) not in new
    assert any("~/.codex" in n and "write" in n and "read" in n for n in notes)
    problems = setup.sandbox.profile_problems(setup.doctor.read_toml(new))
    assert len(problems) == 1 and "~/.codex" in problems[0]


@pytest.fixture
def system(tmp_path, monkeypatch):
    """The administrator files' places in the test's own folder."""
    monkeypatch.setattr(setup.sandbox, "CLAUDE_MANAGED", tmp_path / "system" / "ClaudeCode" / "managed-settings.json")
    monkeypatch.setattr(setup.sandbox, "CODEX_REQUIREMENTS", tmp_path / "system" / "codex" / "requirements.toml")
    monkeypatch.setattr(setup.sandbox, "OUTRANKING", {})
    return tmp_path / "system"


def test_setup_stages_both_files_prints_the_command_for_each_and_installs_neither(system):
    lines = setup.stage_sandbox(["claude", "codex"], seal=True)
    for name in ("claude", "codex"):
        staged = setup.sandbox.staged(name)
        assert staged.read_text(encoding="utf-8") == setup.sandbox.expected(name) and stat_mode(staged) == 0o644
        assert any(setup.sandbox.install_command(name) in line for line in lines), name
        assert not setup.sandbox.target(name).exists()
    assert not system.exists()
    codex = [line for line in lines if line.startswith("codex config: ")]  # Codex's profile, sealed: the rollout's step 2
    assert any("read-only to Codex" in line for line in codex)
    again = setup.stage_sandbox(["claude", "codex"], seal=True)  # a rerun stages the same bytes and says the same
    assert again == ["codex config: already set"] + lines[len(codex):]
    assert setup.stage_sandbox(["claude"], seal=True) == lines[len(codex):len(codex) + 1]  # only for the harnesses here
    ordinary = setup.stage_sandbox(["claude", "codex"])  # a plugin or full run: staged, the commands left to the rollout
    assert all("sudo" not in line and "after its pilot" in line for line in ordinary) and len(ordinary) == 2


@pytest.mark.parametrize("config", ['{"claude_homes": ["~/.claude-team", ".claude-other"]}', "{not json"])
def test_nothing_is_staged_while_the_claude_folders_the_config_names_cannot_be_read(system, config):
    """B1 of review round 1: the sealed set is built from every Claude folder the config names, and one value that names
    no folder, or a config that will not parse, dropped the others from the file setup staged, which the doctor then
    offered to install. Setup refuses to stage, naming the config, until it reads in full."""
    setup.paths.config_file().parent.mkdir(parents=True, exist_ok=True)
    setup.paths.config_file().write_text(config, encoding="utf-8")
    for clients in (["claude"], ["claude", "codex"]):
        with pytest.raises(setup.SetupError, match="nothing staged.*config.json"):
            setup.stage_sandbox(clients, seal=True)
    assert not setup.sandbox.staged("claude").exists() and not setup.sandbox.staged("codex").exists()


def test_a_staged_file_installed_by_the_principal_is_verified_and_no_command_is_printed_again(system, monkeypatch):
    setup.stage_sandbox(["claude"])
    there = setup.sandbox.target("claude")
    there.parent.mkdir(parents=True)
    there.write_text(setup.sandbox.expected("claude"), encoding="utf-8")
    monkeypatch.setattr(setup.sandbox, "admin_problems", lambda path: [])
    lines = setup.stage_sandbox(["claude"])
    assert lines == [f"sandbox: Claude Code's managed settings installed at {there}, holding the keys"]


def test_a_dry_run_stages_nothing_and_the_sandbox_command_stages_for_the_harnesses_here(tmp_path, system, monkeypatch, capsys):
    claude, _ = fake_cli(tmp_path, "claude", {"--version": (0, "2.1.316")})
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: claude if name == "claude" else None)
    before = home_tree()
    assert setup.main(["sandbox", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "would stage Claude Code's managed settings" in out and "Codex" not in out and home_tree() == before
    assert setup.main(["sandbox"]) == 0
    out = capsys.readouterr().out
    assert setup.sandbox.install_command("claude") in out and setup.RESTART not in out
    assert setup.sandbox.staged("claude").is_file() and not setup.sandbox.staged("codex").exists()
    assert not system.exists()


def test_the_install_reference_says_how_the_two_files_are_installed_and_what_they_hold():
    reference = " ".join((Path(setup.__file__).resolve().parents[1] / "references" / "harness-install.md")
                         .read_text(encoding="utf-8").split())
    for said in ("setup.py sandbox", "/Library/Application Support/ClaudeCode/managed-settings.json",
                 "/etc/codex/requirements.toml", "sudo", "synthesis doctor --seal", "allow_managed_hooks_only",
                 "`.mcp.json`", "`excludedCommands`"):
        assert said in reference, said


@pytest.fixture
def pilot(tmp_path, monkeypatch):
    seat = Path.home() / ".claude-test"
    seat.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(seat))
    binary, log = fake_cli(tmp_path, "claude", {"auth status --json": (0, {"loggedIn": True}), "--settings": (17, "")})
    monkeypatch.setenv("SYNTHESIS_CLAUDE_BIN", binary)
    return seat / "projects", log


def test_pilot_diagnoses_an_empty_profile_without_creating_a_record(pilot, system, capsys):
    root, log = pilot
    assert setup.main(["sandbox-pilot", "--start", "--dry-run"]) == 0
    assert not root.exists() and not log.exists()
    assert setup.main(["sandbox-pilot"]) == 0
    assert "No pilot started" in capsys.readouterr().out
    assert calls(log) == ["auth status --json"]
    assert not root.exists() and not setup.sandbox.staged("claude").exists() and not system.exists()


def test_pilot_rechecks_in_launching_terminal_and_preserves_session_settings(pilot, system, monkeypatch):
    root, log = pilot
    root.mkdir()
    existing = root / "existing.jsonl"
    existing.write_text("untouched")
    for stream in (sys.stdin, sys.stdout):
        monkeypatch.setattr(stream, "isatty", lambda: True)
    assert setup.main(["sandbox-pilot"]) == 0
    assert setup.main(["sandbox-pilot", "--start"]) == 17
    before, settings = log.read_text().split("--settings ")
    assert before.splitlines() == ["auth status --json"] * 2
    assert settings == setup.sandbox.expected("claude") + "\n"
    assert list(root.iterdir()) == [existing] and existing.read_text() == "untouched"
    assert not setup.sandbox.staged("claude").exists() and not system.exists()


@pytest.mark.parametrize("status", [(0, {"loggedIn": False}), (1, {"loggedIn": True}), (0, {"loggedIn": "true"}),
                                    (0, {"email": "private-address"}), (0, "unreadable")])
def test_pilot_reports_both_failures_in_the_restricted_process(pilot, tmp_path, monkeypatch, capsys, status):
    root, log = pilot
    (Path.home() / ".claude" / "projects").mkdir(parents=True)  # a different accessible profile
    fake_cli(tmp_path, "claude", {"auth status --json": status})
    for stream in (sys.stdin, sys.stdout):
        monkeypatch.setattr(stream, "isatty", lambda: True)

    def blocked(*args, **kwargs):
        assert kwargs["dir"] == root
        raise PermissionError()

    monkeypatch.setattr(setup.tempfile, "mkdtemp", blocked)
    assert setup.main(["sandbox-pilot", "--start"]) == 1
    out = capsys.readouterr().out
    assert "sign-in" in out and "transcript folder" in out and "No pilot started" in out and "private-address" not in out
    assert not root.exists() and calls(log) == ["auth status --json"]


def test_pilot_refuses_a_redirected_transcript_folder_and_a_noninteractive_start(pilot, tmp_path, monkeypatch, capsys):
    root, log = pilot
    other = tmp_path / "other"
    other.mkdir()
    root.symlink_to(other, target_is_directory=True)
    assert setup.main(["sandbox-pilot"]) == 1
    assert "transcript folder" in capsys.readouterr().out and not list(other.iterdir())
    root.rename(root.parent / "saved")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert setup.main(["sandbox-pilot", "--start"]) == 1
    assert "interactive terminal" in capsys.readouterr().out and calls(log) == ["auth status --json"] * 2


def test_pilot_holds_changed_sign_in_and_failed_probe_before_launch(pilot, tmp_path, monkeypatch, capsys):
    root, log = pilot
    for stream in (sys.stdin, sys.stdout):
        monkeypatch.setattr(stream, "isatty", lambda: True)
    assert setup.main(["sandbox-pilot"]) == 0
    fake_cli(tmp_path, "claude", {"auth status --json": (0, {"loggedIn": False})})
    assert setup.main(["sandbox-pilot", "--start"]) == 1
    assert "could not confirm sign-in" in capsys.readouterr().out
    fake_cli(tmp_path, "claude", {"auth status --json": (0, {"loggedIn": True})})

    def blocked(dir):
        assert Path(dir).parent == root
        raise PermissionError()

    monkeypatch.setattr(setup.tempfile, "NamedTemporaryFile", blocked)
    assert setup.main(["sandbox-pilot", "--start"]) == 1
    assert "transcript folder" in capsys.readouterr().out and not root.exists()
    assert calls(log) == ["auth status --json"] * 3


def test_pilot_rejects_incomplete_settings_before_calling_the_client(pilot, capsys):
    root, log = pilot
    setup.paths.config_file().parent.mkdir(parents=True, exist_ok=True)
    setup.paths.config_file().write_text('{"claude_homes": ["relative-folder"]}')
    assert setup.main(["sandbox-pilot"]) == 1
    assert "absolute" in capsys.readouterr().out and not root.exists() and not log.exists()


def stat_mode(path):
    return path.stat().st_mode & 0o777


# ---- runtime, prompts, interruption and the restart line -------------------------

def test_runtime_installs_and_links_the_cli_only_when_the_name_is_free(tmp_path):
    lines = setup.install_runtime(git_hooks=False)
    assert lines[0].startswith("synthesis runtime") and any("linked" in line for line in lines)
    assert setup.install_runtime(git_hooks=False)[1:] == []
    link = Path.home() / ".local" / "bin" / "synthesis"
    link.unlink()
    link.write_text("#!/bin/sh\n# another launcher\n")
    assert any("belongs to another install" in line for line in setup.install_runtime(git_hooks=False))
    assert link.read_text().endswith("another launcher\n")


def test_runtime_archives_the_4x_command_and_links_its_own(tmp_path):
    """A 4.x install left a managed `synthesis` file on PATH that drove the retired board; setup replaces it."""
    link = Path.home() / ".local" / "bin" / "synthesis"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.write_text("#!/usr/bin/python3 -BIS\n# generated by synthesis-onboarding; managed file\n")
    lines = setup.install_runtime(git_hooks=False)
    archived = [line for line in lines if line.startswith("archived the 4.x synthesis command to ")]
    assert archived and any("linked" in line for line in lines) and link.is_symlink()
    assert (Path(archived[0].rsplit(" ", 1)[1]) / "synthesis").read_text().startswith("#!/usr/bin/python3")


def test_first_config_interview_only_for_a_fresh_config(monkeypatch):
    setup.install.install(setup.REPO)
    answers = iter(["~/workspaces/demo/ai-knowledge-demo", "secret plan"])
    monkeypatch.setattr(setup, "ask", lambda *a, **k: next(answers))
    setup.first_config(interactive=True)
    config = json.loads((setup.install._home() / "config.json").read_text())
    assert config["knowledge_roots"] == ["~/workspaces/demo/ai-knowledge-demo"]
    assert config["forbidden_phrases"][0]["pattern"] == "secret\\ plan"
    assert "approval" in setup.first_config(interactive=True)[0]  # a second run asks nothing


def test_questions_without_a_terminal_name_the_flag(monkeypatch):
    monkeypatch.setattr(setup, "_terminal", lambda: (None, False))
    with pytest.raises(setup.SetupError, match="pass --kb URL"):
        setup.ask("Knowledge repository", "--kb URL")


def test_questions_read_the_terminal_when_stdin_is_a_pipe(tmp_path, monkeypatch):
    tty = tmp_path / "tty"
    tty.write_text("2\n")
    monkeypatch.setattr(setup, "_terminal", lambda: (open(tty), True))
    assert setup.choose("Which?", ["a", "b"], "--x") == "b"


def test_interrupt_prints_a_resume_line(monkeypatch, capsys):
    def interrupted(*a):
        raise KeyboardInterrupt
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: "/bin/true")
    monkeypatch.setattr(setup, "setup_plugins", interrupted)
    assert setup.main(["plugin", "--no-input"]) == 130
    assert "run the same command again to resume" in capsys.readouterr().err


def test_plugin_command_prints_the_restart_sentence(tmp_path, monkeypatch, capsys):
    claude, _ = fake_cli(tmp_path, "claude", {"plugin list": (0, [{"id": PLUGIN_ID, "version": "5", "enabled": True}]),
                                              "plugin": (0, "")})
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: claude if name == "claude" else None)
    monkeypatch.setattr(setup, "configured_ref", lambda client: "stable")
    monkeypatch.setattr(setup, "configure_claude", lambda dry_run=False: [])
    assert setup.main(["plugin", "--no-input"]) == 0
    out = capsys.readouterr().out
    assert f"claude: installing synthesis-skills with {claude} ..." in out and "codex: not found" in out
    assert out.strip().endswith(setup.RESTART)


APPLE_CACHE = ("Library", "Caches", "com.apple.python")


def home_tree() -> dict:
    """Every path under the home folder with its time, apart from the bytecode cache Apple's Python keeps there:
    a temporary home starts with none, so any Python started in it fills one, which is not this code's doing."""
    home = Path.home()
    return {str(p): p.lstat().st_mtime_ns for p in home.rglob("*")
            if (parts := p.relative_to(home).parts)[:3] != APPLE_CACHE and parts not in (APPLE_CACHE[:1], APPLE_CACHE[:2])}


def test_the_home_tree_leaves_out_apples_bytecode_cache_and_nothing_else():
    before = home_tree()
    cache = Path.home() / "Library" / "Caches" / "com.apple.python" / "Applications"
    cache.mkdir(parents=True)
    (cache / "os.cpython-39.pyc").write_bytes(b"x")
    assert home_tree() == before
    (Path.home() / "stray.txt").write_text("x")
    assert set(home_tree()) - set(before) == {str(Path.home() / "stray.txt")}


def test_with_no_harness_setup_stops_before_changing_anything(monkeypatch, capsys):
    """2026-10-30: a Mac with no harness setup could find got a runtime nothing used and a restart sentence."""
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: None)
    before = home_tree()
    assert setup.main(["all", "--no-input"]) == 1
    out = capsys.readouterr().out
    assert out.startswith("stopped: no Claude Code, Codex, Muse, OpenCode or Antigravity on this Mac") and "claude.com/download" in out
    assert setup.RESTART not in out
    assert setup.main(["plugin", "--no-input", "--clients", "codex"]) == 1
    assert capsys.readouterr().out.startswith("stopped: no Codex on this Mac")
    assert home_tree() == before


@pytest.mark.parametrize("client", ["claude", "codex", "muse"])
def test_uninstall_keeps_shared_files_when_the_client_cannot_remove_its_plugin(tmp_path, monkeypatch, capsys, client):
    """A busy package manager can be retried. The installed files must still be available to its plugin."""
    binary, log = fake_cli(tmp_path, client, {"plugin": (1, "package is in use")})
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: binary if name == client else None)
    monkeypatch.setattr(setup, "plugin_entry", lambda name, found: {"id": PLUGIN_ID} if name == client else None)
    cleanup = []
    monkeypatch.setattr(setup, "remove_collections", lambda *args: cleanup.append("collections") or [])
    monkeypatch.setattr(setup, "remove_codex_hooks",
                        lambda dry_run=False: cleanup.append("preview" if dry_run else "declarations") or [])
    monkeypatch.setattr(setup.install, "uninstall", lambda **kwargs: cleanup.append("runtime") or [])

    assert setup.main(["uninstall", "--clients", client]) == 1
    assert any("remove" in cmd or "uninstall" in cmd for cmd in calls(log))
    assert cleanup == ["preview"]
    output = capsys.readouterr().out
    assert f"{client}: removal failed" in output and "package is in use" in output
    assert "the runtime stays" in output

    (tmp_path / f"{client}.json").write_text(json.dumps({"plugin": (0, "")}))
    cleanup.clear()
    assert setup.main(["uninstall", "--clients", client]) == 0
    assert cleanup == ["preview", "collections", "declarations", "runtime"]


def test_uninstall_keeps_the_runtime_if_the_final_declaration_read_fails(tmp_path, monkeypatch, capsys):
    binary, _ = fake_cli(tmp_path, "claude", {"plugin": (0, "")})
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: binary)
    monkeypatch.setattr(setup, "plugin_entry", lambda client, *args: {"id": PLUGIN_ID} if client == "claude" else None)
    monkeypatch.setattr(setup, "remove_collections", lambda *args: [])
    calls_to_cleanup = []

    def remove(dry_run=False):
        calls_to_cleanup.append("preview" if dry_run else "apply")
        if not dry_run:
            raise setup.SetupError("settings changed while the client was running")
        return []

    monkeypatch.setattr(setup, "remove_codex_hooks", remove)
    monkeypatch.setattr(setup.install, "uninstall", lambda **kwargs: calls_to_cleanup.append("runtime") or [])
    assert setup.main(["uninstall", "--clients", "claude"]) == 1
    assert calls_to_cleanup == ["preview", "apply"]
    output = capsys.readouterr().out
    assert "settings changed" in output and "the runtime stays" in output


def test_uninstall_removes_the_plugin_with_each_harness_command(tmp_path, monkeypatch, capsys):
    claude, log = fake_cli(tmp_path, "claude", {"plugin list": (0, [{"id": PLUGIN_ID, "version": "5"}]), "plugin": (0, "")})
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: claude if name == "claude" else None)
    setup.install.install(setup.REPO)
    assert setup.main(["uninstall", "--clients", "claude,codex"]) == 0
    out = capsys.readouterr().out
    assert f"plugin uninstall {PLUGIN_ID} --yes" in calls(log)
    assert "claude: removed" in out and "codex: synthesis-skills not installed" in out and "kept" in out


def test_dry_runs_say_what_they_would_do_and_change_nothing(tmp_path, monkeypatch, capsys):
    """A dry run reports in conditional wording (2026-10-20): uninstall's lines said "kept", and the plugin
    command said nothing of the runtime it would install."""
    claude, log = fake_cli(tmp_path, "claude", {"plugin list": (0, [{"id": PLUGIN_ID, "version": "5"}]), "plugin": (0, "")})
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: claude if name == "claude" else None)
    setup.install.install(setup.REPO)
    before = home_tree()
    assert setup.main(["uninstall", "--dry-run", "--clients", "claude"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert "claude: would remove synthesis-skills" in out and any(line.startswith("would keep ") for line in out)
    assert not [line for line in out if line.startswith(("kept ", "removed ", "restored "))]
    monkeypatch.setattr(setup, "configured_ref", lambda client: "stable")
    assert setup.main(["plugin", "--no-input", "--dry-run", "--clients", "claude", "--day-end"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[-2].startswith("runtime: would install it from ") and "would link day-end (auto)" in out[-2]
    assert out[-1] == "Dry run: nothing was changed." and setup.RESTART not in out
    assert calls(log) == ["plugin list --json"] * 2  # no removal, install or update ran
    assert home_tree() == before


def _stand_ins(bin_dir, log, python_ok=True, **extra):
    """git and python3 that log their arguments (python3's version check answers without logging), plus extras."""
    scripts = {"git": f'echo "git $*" >> "{log}"',
               "python3": f'[ "$1" = "-c" ] && exit {0 if python_ok else 1}; [ "$1" = "-V" ] && echo "Python 3.8.9" '
                          f'&& exit 0; echo "python3 $*" >> "{log}"', **extra}
    for name, body in scripts.items():
        (bin_dir / name).write_text(f"#!/bin/sh\n{body}\n")
        (bin_dir / name).chmod(0o755)


def test_onboard_sh_installs_apples_command_line_tools_and_carries_on(tmp_path):
    """A Mac without the Command Line Tools has no git or python3: open Apple's installer, wait, continue."""
    bin_dir, log, installed = tmp_path / "bin", tmp_path / "calls.log", tmp_path / "clt"
    bin_dir.mkdir()
    _stand_ins(bin_dir, log, uname="echo Darwin", sleep="exit 0",
               **{"xcode-select": f'echo "xcode-select $*" >> "{log}"; [ "$1" = "--install" ] && touch "{installed}" '
                                  f'&& exit 0; [ -e "{installed}" ]'})
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "SYNTHESIS_SOURCE": str(tmp_path / "src")}
    done = subprocess.run(["sh", str(setup.REPO / "onboard.sh"), "plugin"], env=env, capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    assert "Command Line Tools" in done.stdout and "click Install" in done.stdout
    steps = log.read_text().splitlines()
    assert steps[:3] == ["xcode-select -p", "xcode-select --install", "xcode-select -p"]
    assert steps[3].startswith("git clone --quiet --branch stable ") and steps[4].startswith("python3 ")
    installed.unlink()
    log.unlink()
    done = subprocess.run(["sh", str(setup.REPO / "onboard.sh"), "plugin", "--dry-run"], env=env, capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 1 and "a dry run installs nothing" in done.stderr
    assert log.read_text().splitlines() == ["xcode-select -p"]  # no installer window, nothing fetched


def test_onboard_sh_names_an_old_python_before_fetching_anything(tmp_path):
    bin_dir, log = tmp_path / "bin", tmp_path / "calls.log"
    bin_dir.mkdir()
    _stand_ins(bin_dir, log, python_ok=False, uname="echo Linux")
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "SYNTHESIS_SOURCE": str(tmp_path / "src")}
    done = subprocess.run(["sh", str(setup.REPO / "onboard.sh")], env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "this python3 is Python 3.8.9; synthesis needs 3.9 or newer" in done.stderr
    assert not log.exists()


def test_onboard_sh_dry_run_runs_from_a_temporary_clone_and_leaves_the_source_alone(tmp_path):
    """onboard.sh fetched the release into ~/.synthesis/v5/source before setup.py ever saw --dry-run."""
    bin_dir, log, temp = tmp_path / "bin", tmp_path / "calls.log", tmp_path / "temp"
    bin_dir.mkdir()
    temp.mkdir()
    _stand_ins(bin_dir, log)
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path / "home"), "TMPDIR": str(temp),
           "SYNTHESIS_SOURCE": str(tmp_path / "source")}
    script = str(setup.REPO / "onboard.sh")
    done = subprocess.run(["sh", script, "org", "--org-repo", "ssh://git@example.test/o/config.git", "--dry-run"],
                          env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    clone, run = log.read_text().splitlines()
    assert clone.startswith("git clone --quiet --depth 1 --branch stable https://github.com/") and str(temp) in clone
    assert run.startswith(f"python3 {clone.split()[-1]}/skills/synthesis-onboarding/scripts/setup.py org --org-repo ")
    assert run.endswith(" --dry-run") and list(temp.iterdir()) == [] and not (tmp_path / "source").exists()
    log.unlink()
    subprocess.run(["sh", script, "plugin"], env=env, capture_output=True, text=True, timeout=60, check=True)
    assert log.read_text().splitlines()[0].endswith(f" {tmp_path / 'source'}")  # without it, the durable checkout


@pytest.fixture
def bootstrap_checkout(tmp_path):
    """A real source checkout and its next release. Stand-ins record the network fetch and setup invocation."""
    import shlex
    import shutil
    source, bin_dir, log = tmp_path / "source checkout", tmp_path / "bin", tmp_path / "calls"
    source.mkdir()
    bin_dir.mkdir()
    real_git = shutil.which("git")
    assert real_git

    def git(*args, repo=source):
        return subprocess.check_output([real_git, "-C", str(repo), *args], text=True, stderr=subprocess.PIPE).strip()

    git("init", "-q", "-b", "stable")
    (source / "notes").write_text("first release\n")
    (source / ".gitignore").write_text("private-local.txt\n")
    git("add", ".")
    git("commit", "-qm", "First release")
    old = git("rev-parse", "HEAD")
    git("remote", "add", "origin", "https://github.com/synthesisengineering/synthesis-skills.git")
    git("update-ref", "refs/remotes/origin/stable", old)
    git("checkout", "-qb", "incoming")
    (source / "notes").write_text("second release\n")
    (source / "private-local.txt").write_text("a new release file\n")
    git("add", "notes")
    git("add", "-f", "private-local.txt")
    git("commit", "-qm", "Next release")
    incoming = git("rev-parse", "HEAD")
    git("checkout", "-q", "stable")
    git("fetch", "-q", ".", "incoming")

    _stand_ins(bin_dir, log, uname="echo Linux")
    # Only the fetch/clone transport and the harness calls are stand-ins. Git itself reads the user's
    # branch, index and files and performs the checkout. FETCH_HEAD already holds the fixture release.
    wrapper = bin_dir / "git"
    wrapper.write_text("#!/bin/sh\n" + "for arg do\n  case \"$arg\" in\n" +
                       f"    fetch) echo fetch >> {shlex.quote(str(log))}; exit 0;;\n" +
                       f"    clone) echo clone >> {shlex.quote(str(log))}; exit 9;;\n" +
                       f"  esac\ndone\nexec {shlex.quote(real_git)} \"$@\"\n")

    def onboard(repo=source):
        env = dict(os.environ, PATH=str(bin_dir) + os.pathsep + os.environ["PATH"], SYNTHESIS_SOURCE=str(repo))
        return subprocess.run(["sh", str(setup.REPO / "onboard.sh"), "plugin"], env=env, capture_output=True,
                              text=True, timeout=10)
    return source, log, git, onboard, old, incoming


@pytest.mark.parametrize("kind", ["working edit", "staged edit", "untracked note", "topic branch", "detached local commit",
                                  "unpublished stable commit", "linked checkout", "other repository"])
def test_onboard_preserves_an_existing_development_checkout(bootstrap_checkout, tmp_path, kind):
    source, log, git, onboard, old, _ = bootstrap_checkout
    if kind in ("working edit", "staged edit", "detached local commit", "unpublished stable commit"):
        if kind == "detached local commit":
            git("checkout", "-q", "--detach", old)
        (source / "notes").write_text("unfinished chapter\n")
        if kind != "working edit":
            git("add", "notes")
        if kind.endswith("commit"):
            git("commit", "-qm", "Unpublished chapter")
    elif kind == "untracked note":
        (source / "new-note").write_text("untracked chapter\n")
    elif kind == "topic branch":
        git("checkout", "-qb", "book-edits")
    elif kind == "linked checkout":
        linked = tmp_path / "linked"
        git("worktree", "add", "-q", "--detach", str(linked), old)
        source = linked
    else:
        git("remote", "set-url", "origin", "https://example.test/another/source.git")

    def state():
        return (git("rev-parse", "HEAD", repo=source), git("rev-parse", "--abbrev-ref", "HEAD", repo=source),
                git("ls-files", "--stage", repo=source), git("status", "--porcelain", repo=source),
                {f.name: f.read_bytes() for f in source.iterdir() if f.is_file()})

    before = state()
    result = onboard(source)
    assert result.returncode != 0 and "SYNTHESIS_SOURCE" in result.stderr, result
    assert not log.exists() and state() == before


@pytest.mark.parametrize("detached", [False, True])
def test_onboard_updates_a_clean_published_checkout(bootstrap_checkout, detached):
    source, log, git, onboard, old, incoming = bootstrap_checkout
    if detached:
        git("checkout", "-q", "--detach", old)
    result = onboard()
    assert result.returncode == 0, result.stderr
    assert git("rev-parse", "HEAD") == incoming and git("rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
    assert log.read_text().splitlines() == ["fetch", f"python3 {source}/skills/synthesis-onboarding/scripts/setup.py plugin"]


def test_onboard_keeps_an_ignored_file_when_a_release_adds_its_path(bootstrap_checkout):
    source, log, git, onboard, old, _ = bootstrap_checkout
    own = source / "private-local.txt"
    own.write_text("my local copy\n")
    result = onboard()
    assert result.returncode and own.read_text() == "my local copy\n"
    assert git("rev-parse", "HEAD") == old and "python3 " not in log.read_text()


# ---- the day-end launcher and nudge ---------------------------------------------

@pytest.fixture
def day_end(tmp_path, monkeypatch):
    """The runtime installed with the day-end copies, and launchctl replaced by a logging fake."""
    import shutil
    plugin = tmp_path / "plugin"
    shutil.copytree(setup.REPO / "synthesis", plugin / "synthesis", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(setup.REPO / "skills" / "synthesis-daily-rituals" / "scripts",
                    plugin / "skills" / "synthesis-daily-rituals" / "scripts", ignore=shutil.ignore_patterns("*.py"))
    setup.install.install(plugin)
    launchctl, log = fake_cli(tmp_path, "launchctl", {"bootout": (3, "not loaded"), "bootstrap": (0, "")})
    monkeypatch.setattr(setup, "LAUNCHCTL", launchctl)
    return log


def test_day_end_links_the_launcher_and_schedules_the_installed_nudge(day_end):
    import plistlib
    lines = setup.register_day_end("codex")
    home = setup.install._home()
    link = Path.home() / ".local" / "bin" / "day-end"
    assert os.readlink(link) == str(home / "bin" / "day-end") and (home / "agent-cli").read_text() == "codex\n"
    spec = plistlib.loads(setup._nudge_plist().read_bytes())
    assert str(home / "bin" / "day-end-nudge.sh") in spec["ProgramArguments"][-1]
    assert spec["Label"] == "com.synthesis.day-end-nudge" and len(spec["StartCalendarInterval"]) == 5
    assert calls(day_end)[-1].startswith("bootstrap gui/") and any("16:55" in line for line in lines)


def test_day_end_refuses_to_replace_a_real_file(day_end):
    link = Path.home() / ".local" / "bin" / "day-end"
    link.parent.mkdir(parents=True)
    link.write_text("#!/bin/sh\n# mine\n")
    with pytest.raises(setup.SetupError, match="refusing to replace"):
        setup.register_day_end()
    assert link.read_text().endswith("# mine\n") and not setup._nudge_plist().exists()


def test_day_end_without_launchctl_writes_but_does_not_load(day_end):
    setup.register_day_end(load=False)
    assert setup._nudge_plist().exists() and calls(day_end) == []


def test_an_older_schedule_is_archived_before_it_is_replaced(day_end):
    plist = setup._nudge_plist()
    plist.parent.mkdir(parents=True)
    plist.write_text("<plist><dict><key>ProgramArguments</key><array><string>/old/nudge.sh</string></array></dict></plist>")
    lines = setup.register_day_end(load=False)
    assert any("archived the previous nudge schedule" in line for line in lines)
    assert list((setup.install._home() / "archive").glob("*/com.synthesis.day-end-nudge.plist"))


def test_uninstall_removes_only_a_schedule_and_link_that_point_at_this_install(day_end):
    setup.register_day_end(load=False)
    assert any("removed the nudge schedule" in line for line in setup.unregister_day_end())
    assert not setup._nudge_plist().exists() and not os.path.lexists(Path.home() / ".local" / "bin" / "day-end")
    assert calls(day_end)[-1].startswith("bootout gui/")
    plist, link = setup._nudge_plist(), Path.home() / ".local" / "bin" / "day-end"
    plist.write_text("<plist><dict><key>ProgramArguments</key><array><string>/other/nudge.sh</string></array></dict></plist>")
    link.symlink_to("/other/day-end")
    lines = setup.unregister_day_end()
    assert plist.exists() and link.is_symlink() and len([l for l in lines if l.startswith("kept")]) == 2


@pytest.mark.parametrize("login", [False, True], ids=["a login shell that defines none", "a login shell that defines another"])
@pytest.mark.parametrize("chosen", [False, True], ids=["installed with no home of its own", "installed with a home of its own"])
def test_the_weekday_nudge_runs_with_the_home_selected_at_install(day_end, tmp_path, monkeypatch, chosen, login):
    """The nudge asks the ritual log under the synthesis home which workspaces still owe a close. Scheduled by an
    install made with a home of its own, its job carried no home: it ran that install's script on the default
    home's log, as the hourly copy of transcripts did."""
    home = setup.install._home()
    if not chosen:
        monkeypatch.delenv("SYNTHESIS_HOME")                          # the default home, the same folder here
    setup.register_day_end(load=False)
    monkeypatch.delenv("SYNTHESIS_HOME", raising=False)               # launchd starts the job with none of the installer's shell
    runs = _started_by_launchd(tmp_path, "export SYNTHESIS_HOME=/elsewhere/home\n" if login else "", nudge=True)
    assert [(run["words"], run["SYNTHESIS_HOME"]) for run in runs] == [([], str(home) if chosen else "/elsewhere/home" if login else None)]
    assert any("removed the nudge schedule" in said for said in setup.unregister_day_end())    # and it is still this install's


def test_day_end_before_install_says_what_to_run_first():
    with pytest.raises(setup.SetupError, match="not installed"):
        setup.register_day_end()


# ---- the hourly copy of session transcripts -------------------------------------
# 2026-11-11: the archive had no trigger of its own. A transcript was copied only when some session ran resume,
# handoff or a ritual, and one that no session exported in time was skipped.

def test_the_hourly_export_is_scheduled_to_run_the_installed_command(day_end):
    import plistlib
    lines = setup.register_sessions_export()
    command = setup.install._home() / "bin" / "synthesis"
    spec = plistlib.loads(setup._export_plist().read_bytes())
    assert spec["Label"] == "com.synthesis.sessions-export" and spec["StartInterval"] == 3600 and spec["RunAtLoad"] is True
    assert f'"{command}" sessions export --all --scheduled; ' in spec["ProgramArguments"][-1]
    assert f'"{command}" sessions sync' in spec["ProgramArguments"][-1]
    assert calls(day_end)[-1].startswith("bootstrap gui/") and any("every hour" in line for line in lines)


def test_neither_schedule_writes_its_log_where_a_sandboxed_shell_can_put_a_link(day_end):
    """2026-12-24: launchd opens a job's log with the account's full access, through any link, and both logs lay in /tmp,
    which a sandboxed chat's shell writes: a link there would have added the job's output to a file it may not touch."""
    import plistlib
    setup.register_day_end(load=False)
    setup.register_sessions_export(load=False)
    logs = Path.home() / "Library" / "Logs" / "synthesis"
    for plist in (setup._nudge_plist(), setup._export_plist()):
        named = {value for key, value in plistlib.loads(plist.read_bytes()).items() if key.endswith("Path")}
        assert named == {str(logs / f"{plist.stem}.log")} == set(setup.install.job_logs(plist))
    assert logs.is_dir() and not list(logs.iterdir())  # launchd makes the file, never the folder
    template = setup.REPO / "skills" / "synthesis-daily-rituals" / "scripts" / "com.synthesis.day-end-nudge.plist"
    assert not setup.install.job_logs(template)  # one copied by hand logs nowhere, and names no place that is not there


def test_the_export_schedule_without_launchctl_is_written_and_not_loaded(day_end):
    setup.register_sessions_export(load=False)
    assert setup._export_plist().exists() and calls(day_end) == []


HOMES = ("SYNTHESIS_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_DATA_HOME", "SYNTHESIS_CLAUDE_DESKTOP_DIR")  # the runtime's folder, and where each harness keeps transcripts
CHOSEN = {"none": (), **{name: (name,) for name in HOMES}, "all": HOMES}


def _started_by_launchd(tmp_path, profile: str = "", nudge: bool = False) -> list:
    """What the scheduled job's command is given when launchd starts the job: the job's own program arguments and
    environment variables, the person's login shell (`profile` is what theirs defines) and nothing of the shell
    the installer ran in. The installed command is replaced by one that writes down its words and its homes.
    The job is the hourly copy's, or with `nudge` the weekday nudge's."""
    import plistlib
    spec, seen = plistlib.loads((setup._nudge_plist() if nudge else setup._export_plist()).read_bytes()), tmp_path / "seen.jsonl"
    (setup.install._home() / "bin" / ("day-end-nudge.sh" if nudge else "synthesis")).write_text(
        f"#!{sys.executable}\nimport json, os, sys\nopen({str(seen)!r}, 'a').write(json.dumps("
        f"{{'words': sys.argv[1:], **{{name: os.environ.get(name) for name in {HOMES!r}}}}}) + '\\n')\n")
    (Path.home() / ".bash_profile").write_text(profile)
    done = subprocess.run(spec["ProgramArguments"], capture_output=True, text=True, timeout=60,
                          env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin", **spec.get("EnvironmentVariables", {})})
    assert done.returncode == 0, done.stderr
    return [json.loads(line) for line in seen.read_text().splitlines()]


@pytest.mark.parametrize("login", [False, True], ids=["a login shell that defines none", "a login shell that defines others"])
@pytest.mark.parametrize("chosen", CHOSEN.values(), ids=CHOSEN.keys())
def test_the_scheduled_copy_runs_with_each_home_selected_at_install(day_end, tmp_path, monkeypatch, chosen, login):
    """2026-11-12, a second review: an install made with homes of its own (`SYNTHESIS_HOME` for the runtime, the
    three folders the harnesses keep transcripts under) scheduled a job that carried none of them, so the job ran
    that install's command against the default home. Each one set when the schedule is installed goes with the
    job, also where the login shell defines another; one not set is left to the login shell, as before."""
    picked = {"SYNTHESIS_HOME": str(setup.install._home()), "CLAUDE_CONFIG_DIR": str(tmp_path / "custom" / "claude config"),
              "CODEX_HOME": str(tmp_path / "custom" / "it's $HOME; \"codex\""), "XDG_DATA_HOME": str(tmp_path / "custom" / "xdg"),
              "SYNTHESIS_CLAUDE_DESKTOP_DIR": str(tmp_path / "custom" / "the desktop app")}
    for name in HOMES:
        if name in chosen:
            monkeypatch.setenv(name, picked[name])
        else:
            monkeypatch.delenv(name, raising=False)
    setup.register_sessions_export(load=False)
    for name in HOMES:                                         # launchd starts the job with none of the installer's shell
        monkeypatch.delenv(name, raising=False)
    elsewhere = {name: f"/elsewhere/{name.lower()}" for name in HOMES}
    runs = _started_by_launchd(tmp_path, "".join(f"export {name}={folder}\n" for name, folder in elsewhere.items()) if login else "")
    assert [run["words"] for run in runs] == [["sessions", "export", "--all", "--scheduled"], ["sessions", "sync"]]
    for name in HOMES:
        wanted = picked[name] if name in chosen else elsewhere[name] if login else None
        assert [run[name] for run in runs] == [wanted, wanted], name


def test_a_home_set_to_nothing_at_install_is_left_to_the_login_shell(day_end, tmp_path, monkeypatch):
    """A variable set to an empty string selects the default folder, as an unset one does: nothing goes with the job."""
    for name in HOMES[1:]:
        monkeypatch.setenv(name, "")
    setup.register_sessions_export(load=False)
    for name in HOMES:
        monkeypatch.delenv(name, raising=False)
    runs = _started_by_launchd(tmp_path)
    assert len(runs) == 2 and all(run[name] is None for run in runs for name in HOMES[1:])
    assert all(run["SYNTHESIS_HOME"] == str(setup.install._home()) for run in runs)


@pytest.mark.parametrize("status", [1, 2, 0])
def test_the_scheduled_job_runs_the_sync_whatever_the_exports_exit_status(day_end, tmp_path, status):
    """The export exits 1 when it could not copy something. The job's line runs the sync after it all the same, so
    what was copied still reaches the sessions repos, and the job ends with the sync's own status."""
    import plistlib
    setup.register_sessions_export(load=False)
    spec, seen = plistlib.loads(setup._export_plist().read_bytes()), tmp_path / "seen.txt"
    (setup.install._home() / "bin" / "synthesis").write_text(
        f"#!{sys.executable}\nimport sys\nopen({str(seen)!r}, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
        f"sys.exit({status} if sys.argv[1:3] == ['sessions', 'export'] else 0)\n")
    done = subprocess.run(spec["ProgramArguments"], capture_output=True, text=True, timeout=60,
                          env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin"})
    assert seen.read_text().splitlines() == ["sessions export --all --scheduled", "sessions sync"] and done.returncode == 0, done.stderr


def test_uninstall_removes_only_an_export_schedule_that_runs_this_install(day_end):
    setup.register_sessions_export(load=False)
    assert any("removed the export schedule" in line for line in setup.unregister_sessions_export())
    assert not setup._export_plist().exists() and calls(day_end)[-1].startswith("bootout gui/")
    plist = setup._export_plist()
    plist.write_text("<plist><dict><key>ProgramArguments</key><array><string>/other/synthesis sessions export</string></array></dict></plist>")
    assert plist.exists() and any(line.startswith("kept") for line in setup.unregister_sessions_export())
    near = f'"{setup.install._home() / "bin" / "synthesis"}-old" sessions export --all'            # a command whose path only begins like this install's
    plist.write_text(f"<plist><dict><key>ProgramArguments</key><array><string>{near}</string></array></dict></plist>")
    assert plist.exists() and any(line.startswith("kept") for line in setup.unregister_sessions_export())


# 2026-11-12, a second review: a schedule was taken for this install's when this install's path stood anywhere in its
# line, so one whose command only ended with that path, and `echo <that path>`, were unloaded and removed. A schedule
# is this install's when the program of every command its line runs is this install's, the whole path.

def _scheduled(line, plist: Path = None) -> Path:
    """A schedule file whose login shell is given `line`; a list is its program arguments whole, bytes the file itself."""
    import plistlib
    plist = plist or setup._export_plist()
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(line if isinstance(line, bytes) else plistlib.dumps(
        {"Label": plist.stem, "ProgramArguments": line if isinstance(line, list) else ["/bin/bash", "-lc", line]}))
    return plist


ANOTHERS = {  # {own} is this install's command: none of these runs it as the program of each of its commands
    "a command whose path ends with this install's": '"/Volumes/backup{own}" sessions export --all; "/Volumes/backup{own}" sessions sync',
    "this install's path handed to echo": 'echo "{own}" sessions export --all',
    "this install's path as the last word of another program": "/bin/echo {own}",
    "a sibling whose name begins like it": '"{own}-old" sessions export --all; "{own}-old" sessions sync',
    "a sibling named with a hash sign": "{own}#old sessions export --all",
    "this install's path as a variable for another command": 'SYNTHESIS={own} "/other/bin/synthesis" sessions export --all',
    "this install's path as a home another command is given": 'export SYNTHESIS_HOME={own}; "/other/bin/synthesis" sessions export --all',
    "this install's path inside the words handed to a shell": '/bin/sh -c "{own} sessions export --all"',
    "this install's command after another program's": 'echo start; "{own}" sessions export --all',
    "another program on the line after this install's command": '"{own}" sessions export --all\n/other/bin/synthesis sessions sync',
    "a line with a quote left open": '"{own} sessions export --all',
    "a line that runs nothing": "export SYNTHESIS_HOME=/custom",
    "another program given this install's path, with no shell": ["/usr/bin/env", "{own}", "sessions", "export"],
    "a line that is no text": ["/bin/bash", "-lc", 41],
    "a file cut short": b"<plist><dict><key>ProgramArguments</key><array><string>/bin/bash</string><string>-lc</string><string>{own}",
    "a file that holds no dictionary": b"<plist><array><string>{own}</string></array></plist>",
}


@pytest.mark.parametrize("line", ANOTHERS.values(), ids=ANOTHERS.keys())
def test_uninstall_keeps_an_export_schedule_whose_own_command_is_not_this_installs(day_end, line):
    own = str(setup.install._home() / "bin" / "synthesis")
    named = [word.replace("{own}", own) if isinstance(word, str) else word for word in line] if isinstance(line, list) else \
        line.replace(b"{own}", own.encode()) if isinstance(line, bytes) else line.replace("{own}", own)
    plist = _scheduled(named)
    assert any(said.startswith("would keep") for said in setup.unregister_sessions_export(dry_run=True))
    assert any(said.startswith("kept") for said in setup.unregister_sessions_export())
    assert plist.exists() and calls(day_end) == []                       # nothing was asked of launchctl


OWN = {  # and these are this install's, however the line around its command is written
    "the two commands alone": '"{own}" sessions export --all; "{own}" sessions sync',
    "homes set first, one with a quote and a semicolon in it": "export SYNTHESIS_HOME=/custom; export CODEX_HOME='/it'\"'\"'s; \"x\"'; "
                                                               '"{own}" sessions export --all; "{own}" sessions sync',
    "the command replacing its shell": 'exec "{own}" sessions export --all',
    "the command with no shell": ["{own}", "sessions", "export", "--all"],
}


@pytest.mark.parametrize("line", OWN.values(), ids=OWN.keys())
def test_uninstall_removes_an_export_schedule_whose_every_command_is_this_installs(day_end, line):
    own = str(setup.install._home() / "bin" / "synthesis")
    plist = _scheduled([word.replace("{own}", own) for word in line] if isinstance(line, list) else line.replace("{own}", own))
    assert any("removed the export schedule" in said for said in setup.unregister_sessions_export())
    assert not plist.exists() and calls(day_end)[-1].startswith("bootout gui/")


@pytest.mark.parametrize("program, words, kept", [
    ("/bin/echo", ["/bin/bash", "-lc", '"{own}" sessions export --all; "{own}" sessions sync'], True),
    ("/Volumes/backup{own}", ["{own}", "sessions", "export", "--all"], True),
    ("{own}", ["synthesis", "sessions", "export", "--all"], False),
], ids=["another program handed this install's line", "a path that ends with this install's", "this install's command"])
def test_a_schedule_that_names_its_program_apart_from_its_words_is_matched_by_that_program(day_end, program, words, kept):
    """launchd runs a job's `Program` when the job names one, and hands it `ProgramArguments` only as its words: the
    words then say nothing about what runs."""
    import plistlib
    own = str(setup.install._home() / "bin" / "synthesis")
    plist = _scheduled(plistlib.dumps({"Label": setup.EXPORT_LABEL, "Program": program.replace("{own}", own),
                                       "ProgramArguments": [word.replace("{own}", own) for word in words]}))
    said = setup.unregister_sessions_export()
    assert said[0].startswith("kept" if kept else "removed") and plist.exists() is kept and bool(calls(day_end)) is not kept


def test_a_schedule_this_install_wrote_is_its_own_whatever_homes_it_carries_and_whoever_uninstalls(day_end, tmp_path, monkeypatch):
    for name, folder in zip(HOMES[1:], ("claude config", "it's $HOME; \"codex\"", "xdg")):
        monkeypatch.setenv(name, str(tmp_path / "custom" / folder))
    setup.register_sessions_export(load=False)
    for name in HOMES[1:]:                                             # uninstall runs in a shell that sets none of them
        monkeypatch.delenv(name, raising=False)
    assert any("removed the export schedule" in said for said in setup.unregister_sessions_export())
    assert not setup._export_plist().exists()


def test_a_nudge_schedule_whose_command_only_ends_like_this_installs_is_anothers(day_end):
    """The weekday nudge is matched the same way: another install's schedule is archived before this one replaces it,
    and uninstall keeps it."""
    nudge = setup.install._home() / "bin" / "day-end-nudge.sh"
    plist = _scheduled(f'exec "/Volumes/backup{nudge}"', setup._nudge_plist())
    assert any(said.startswith("kept") for said in setup.unregister_day_end()) and plist.exists() and calls(day_end) == []
    assert any("archived the previous nudge schedule" in said for said in setup.register_day_end(load=False))
    assert list((setup.install._home() / "archive").glob("*/com.synthesis.day-end-nudge.plist"))
    assert any("removed the nudge schedule" in said for said in setup.unregister_day_end()) and not plist.exists()


def test_another_installs_export_schedule_is_set_aside_before_this_one_replaces_it(day_end):
    """One label holds one schedule. Installing this one replaced another install's without a word, and with it
    that install's hourly copy. It is archived first, as a nudge schedule is, and the setup says where."""
    import plistlib
    other = '"/another/v5/bin/synthesis" sessions export --all; "/another/v5/bin/synthesis" sessions sync'
    _scheduled(other)
    lines = setup.register_sessions_export(load=False)
    kept = list((setup.install._home() / "archive").glob("*/com.synthesis.sessions-export.plist"))
    assert len(kept) == 1 and plistlib.loads(kept[0].read_bytes())["ProgramArguments"][-1] == other
    assert any("archived" in line and str(kept[0].parent) in line for line in lines)
    assert setup.install.runs_only(setup._export_plist(), setup.install._home() / "bin" / "synthesis")
    assert not any("archived" in line for line in setup.register_sessions_export(load=False))        # its own is replaced in place
    assert len(list((setup.install._home() / "archive").glob("*/com.synthesis.sessions-export.plist"))) == 1


# 2026-11-12: the doctor answered ok for a loaded schedule that ran another install's command, while this home's stamp
# was fresh from its own sessions' exports. Whose schedule it is, is told in one place in the core, which the setup
# asks before it replaces or removes one and the doctor asks before it calls the hourly copy healthy.

def _doctor() -> tuple:
    """What the doctor says of the hourly copy for this home, where launchd holds the schedule loaded and an export
    has just finished: the status and the words."""
    from datetime import datetime
    stamp = setup.install._home() / "sessions" / ".state" / "export.json"
    stamp.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    stamp.write_text(json.dumps({"exported": now, "scheduled": now}))  # the schedule's own run, as its command marks it
    found = setup.doctor.check_sessions_export(setup._export_plist(), stamp, run=lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "", ""))
    return found.status, found.detail


@pytest.mark.parametrize("line", [*ANOTHERS.values(), *OWN.values()], ids=[*ANOTHERS, *OWN])
def test_the_doctor_and_the_setup_tell_whose_schedule_it_is_the_same_way(day_end, line):
    """Every schedule the uninstall keeps as not this install's, the doctor fails on; every one the uninstall removes
    as this install's, the doctor takes for the hourly copy."""
    own = str(setup.install._home() / "bin" / "synthesis")
    named = [word.replace("{own}", own) if isinstance(word, str) else word for word in line] if isinstance(line, list) else \
        line.replace(b"{own}", own.encode()) if isinstance(line, bytes) else line.replace("{own}", own)
    _scheduled(named)
    status, detail = _doctor()
    kept = setup.unregister_sessions_export(dry_run=True)[0].startswith("would keep")
    assert kept is (line in ANOTHERS.values()) and status == ("fail" if kept else "ok"), detail
    assert not kept or ("not this install's ~/.synthesis/v5/bin/synthesis" in detail and "--sessions-export" in detail)
    assert not hasattr(setup, "_points_at")                              # the setup keeps no test of its own


def test_the_doctor_fails_once_another_installs_setup_has_replaced_this_schedule(day_end, tmp_path, monkeypatch):
    """One label holds one schedule. A second install, made with a home of its own, schedules its hourly copy: this
    install's schedule is set aside, and from then on nothing copies this home's transcripts on a schedule. This
    home's doctor says so and names the command that runs, and this home's setup puts its own schedule back."""
    setup.register_sessions_export(load=False)
    assert _doctor()[0] == "ok"
    with monkeypatch.context() as second:
        second.setenv("SYNTHESIS_HOME", str(tmp_path / "second" / "v5"))
        setup.install.install(tmp_path / "plugin")
        assert any("archived another install's export schedule" in said for said in setup.register_sessions_export(load=False))
        assert _doctor()[0] == "ok"                                      # the second home's hourly copy is its own
    status, detail = _doctor()
    assert status == "fail" and f"runs {tmp_path / 'second' / 'v5' / 'bin' / 'synthesis'}," in detail
    assert "not this install's ~/.synthesis/v5/bin/synthesis" in detail and "--sessions-export" in detail
    assert any("archived another install's export schedule" in said for said in setup.register_sessions_export(load=False))
    assert _doctor()[0] == "ok"


def test_the_export_schedule_before_install_says_what_to_run_first():
    with pytest.raises(setup.SetupError, match="not installed"):
        setup.register_sessions_export()


# ---- messages between the person's Macs --------------------------------------------------------------------------------
# 2026-12-27: a message to a chat on the person's other Mac was carried by hand. Setup gives this Mac its name, keeps the
# private repositories that carry, and schedules the look; what it cannot do is said at once.

@pytest.fixture
def carried(day_end, tmp_path, monkeypatch):
    """The runtime installed, two private repositories (here on this disk) that keep the conversations of two workspaces,
    and launchd's part of a schedule's first run done in this process. `carried.log` is what launchctl was asked."""
    from types import SimpleNamespace
    from synthesis import macs, paths
    through, checkouts = {}, {}
    for name in ("personal", "client"):
        through[name], checkouts[name] = str(tmp_path / f"{name}.git"), str(tmp_path / "sessions" / name)
        subprocess.run(["git", "init", "--bare", "--quiet", through[name]], check=True)
        subprocess.run(["git", "init", "--quiet", checkouts[name]], check=True)
        subprocess.run(["git", "-C", checkouts[name], "remote", "add", "origin", through[name]], check=True)
    (paths.home() / "config.json").write_text(json.dumps({"sessions_repos": checkouts}))  # in the person's own order
    monkeypatch.setattr(macs, "machine", lambda: "this-one")
    load = setup._load
    monkeypatch.setattr(setup, "_load", lambda plist: (load(plist), macs.look()))
    return SimpleNamespace(through=through, log=day_end, macs=macs, paths=paths, tmp=tmp_path)


def references(address) -> list:
    return subprocess.run(["git", "-C", address, "for-each-ref", "--format=%(refname)"], capture_output=True, text=True).stdout.split()


def test_setup_turns_on_messages_between_macs_and_says_what_the_first_look_found(carried):
    import plistlib
    lines = setup.register_macs("Travel")
    home, plist = setup.install._home(), setup._carry_plist()
    assert carried.macs.setting() == {"name": "Travel", "machine": "this-one", "through": carried.through, "first": "personal"}
    spec, outgoing = plistlib.loads(plist.read_bytes()), carried.paths.board() / "outgoing"
    assert spec["ProgramArguments"] == [str(home / "bin" / "synthesis"), "carry"] and setup.install.runs_only(plist, home / "bin" / "synthesis")
    assert spec["StartInterval"] == 60 and spec["RunAtLoad"] is True and spec["WatchPaths"] == [str(outgoing)] and outgoing.is_dir()
    assert spec["EnvironmentVariables"]["SYNTHESIS_HOME"] == str(home) and "/opt/homebrew/bin" in spec["EnvironmentVariables"]["PATH"].split(":")
    assert set(setup.install.job_logs(plist)) == {str(Path.home() / "Library" / "Logs" / "synthesis" / "com.synthesis.carry.log")}
    assert [line.split()[0] for line in calls(carried.log)] == ["bootout", "bootstrap"] and calls(carried.log)[-1].endswith(str(plist))
    assert "macs: this Mac is Travel to the others" in lines[0] and "the first look read every one of them" in lines[1]
    assert lines[-1] == "No other Mac has been heard from yet. This one is set up as Travel."
    assert all(len(references(address)) == 1 and "/board/travel/" in references(address)[0] for address in carried.through.values())


def test_setup_run_again_keeps_the_name_and_the_repositories_and_loads_the_schedule_anew(carried):
    setup.register_macs("Travel", ", ".join(f"{name}={carried.through[name]}" for name in ("personal", "client")))
    kept = carried.macs.setting()
    setup._carry_plist().unlink()
    assert "this Mac is Travel" in setup.register_macs()[0] and setup._carry_plist().exists()
    assert carried.macs.setting() == kept and kept["first"] == "personal"  # the first one named, whatever the file's order
    setup.register_macs(through=f"client={carried.through['client']}")
    assert carried.macs.setting()["first"] == "client" and not references(carried.through["personal"])


def test_setup_says_what_it_would_turn_on_and_changes_nothing(carried):
    [said] = setup.register_macs("Travel", dry_run=True)
    assert "would call this Mac Travel" in said and carried.through["client"] in said
    assert not carried.macs.setting() and not setup._carry_plist().exists() and not calls(carried.log)


@pytest.mark.parametrize("name, through, why", [
    ("", "", "give this Mac the name you call it by"), ("My Mac", "", "is no name for a Mac here"),
    ("Travel", "personal=https://me:secret@example.com/x.git", "holds a password"), ("Travel", "personal=/nowhere/x.git", "git cannot read /nowhere/x.git")])
def test_what_cannot_carry_is_refused_before_anything_is_kept(carried, name, through, why):
    with pytest.raises((setup.SetupError, ValueError), match=why):
        setup.register_macs(name, through)
    assert not carried.macs.setting() and not setup._carry_plist().exists() and not calls(carried.log)


def test_a_mac_with_no_private_repository_is_asked_for_one(carried):
    carried.paths.write_json(carried.paths.home() / "config.json", {})
    with pytest.raises(setup.SetupError, match="no private repository is known"):
        setup.register_macs("Travel")


def test_a_first_look_that_fails_or_never_comes_is_said_at_once(carried, monkeypatch):
    """What cannot work must be known when it is turned on: a schedule's own environment is not the one setup ran in."""
    def broken(plist):
        os.rename(carried.through["client"], carried.through["client"] + ".gone")
        carried.macs.look()
    monkeypatch.setattr(setup, "_load", broken)
    with pytest.raises(setup.SetupError, match="its first look failed.*client: "):
        setup.register_macs("Travel")
    os.rename(carried.through["client"] + ".gone", carried.through["client"])
    monkeypatch.setattr(setup, "_load", lambda plist: None)
    with pytest.raises(setup.SetupError, match="no look has finished in 0 seconds: read .*com.synthesis.carry.log"):
        setup.register_macs("Travel", limit=0.3)


def test_turning_it_off_takes_this_mac_from_the_others_lists_and_keeps_another_installs_schedule(carried):
    assert setup.unregister_macs() == []
    setup.register_macs("Travel")
    plist = setup._carry_plist()
    assert setup.unregister_macs(dry_run=True)[0].startswith("would remove") and plist.exists() and carried.macs.setting()
    said = setup.unregister_macs()
    assert said[0].startswith("removed the schedule") and said[1:] == ["took Travel off the other Macs' lists"]
    assert not plist.exists() and not carried.macs.setting() and calls(carried.log)[-1].startswith("bootout gui/")
    assert not any(references(address) for address in carried.through.values())
    plist.write_text("<plist><dict><key>ProgramArguments</key><array><string>/other/synthesis</string><string>carry</string></array></dict></plist>")
    assert setup.unregister_macs()[0].startswith("kept") and plist.exists()
    assert any(line.startswith("archived another install's schedule") for line in setup.register_macs("Travel"))


def test_macs_is_a_command_of_its_own_and_uninstall_ends_it(carried, monkeypatch, capsys):
    assert setup.main(["macs", "--name", "Travel", "--no-launchctl"]) == 0
    said = capsys.readouterr().out
    assert "not loaded" in said and setup.RESTART not in said and not calls(carried.log)
    assert setup.main(["macs", "--remove"]) == 0 and "took Travel off" in capsys.readouterr().out
    assert setup.main(["macs", "--remove"]) == 0 and "nothing to remove" in capsys.readouterr().out
    assert setup.main(["macs"]) == 1 and "stopped: macs: give this Mac the name" in capsys.readouterr().out
    setup.register_macs("Travel")
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: None)
    assert setup.main(["uninstall"]) == 0 and "removed the schedule of messages between Macs" in capsys.readouterr().out
    assert not setup._carry_plist().exists()


@pytest.mark.parametrize("answers, tries", [([5, 37, 0], 3), ([0], 1), ([5, 5, 5, 5], 4), ([112], 1)])
def test_a_label_whose_last_run_is_still_ending_is_asked_for_again(monkeypatch, answers, tries):
    """`launchctl bootout` returns before the run it ends is gone, and `bootstrap` answers 5 or 37 until then: a look runs
    for a few seconds of every minute, so setup run again met one."""
    asked, waits = [], []
    monkeypatch.setattr(setup.time, "sleep", waits.append)
    monkeypatch.setattr(setup, "run", lambda argv, timeout=300: asked.append(argv[1]) or subprocess.CompletedProcess(
        argv, 0 if argv[1] == "bootout" else answers[len(asked) - 2], "", "it said why"))
    if answers[-1]:
        with pytest.raises(setup.SetupError, match="could not load .*it said why"):
            setup._load(Path("/x/com.synthesis.carry.plist"))
    else:
        setup._load(Path("/x/com.synthesis.carry.plist"))
    assert asked == ["bootout"] + ["bootstrap"] * tries


# ---- the guard's hooks in Codex's own hooks file, the only copy there (A47) ------------------------------------------
# Codex ties its approval of a plugin's hooks to the plugin's files, so after every release it ran none of a plugin's
# hooks until they were approved again; a hook declared in its own hooks.json is trusted by its declaration alone
# (codex-rs hooks discovery, probed on 0.167 on 2026-11-13 and 11-14). The plugin's Codex manifest declares no hooks, so
# setup declares the guard's four there for every Codex install, with no option, and takes out what synthesis left in
# config.toml for the plugin's own copies.

STABLE = '"$HOME/.synthesis/v5/bin/synthesis-hook"'
PLUGIN_HOOKS = json.loads((setup.REPO / "hooks" / "hooks.json").read_text())
USER_HOOKS = setup.doctor.codex_user_declaration(PLUGIN_HOOKS)
MARK = "# synthesis-setup: codex-user-hooks"  # what 5.40.0's setup wrote on each line it added to config.toml
CORE_KEY = "synthesis-skills-core@synthesis-collections:hooks/hooks.json:pre_tool_use:0:0"


def codex_home(tmp_path, monkeypatch, config="", hooks=None):
    """A Codex home of the test's own: its config.toml, and its hooks.json when given (text as it is, else JSON). The
    stable hook the declaration runs is in place, as setup requires before it declares (review round 2, R2-2)."""
    home = tmp_path / "codex-home"
    home.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(home))
    hook = Path.home() / ".synthesis" / "v5" / "bin" / "synthesis-hook"
    if not hook.exists():
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 0\n")
        hook.chmod(0o755)
    if config is not None:
        (home / "config.toml").write_text(config)
    if hooks is not None:
        (home / "hooks.json").write_text(hooks if isinstance(hooks, str) else json.dumps(hooks, indent=2) + "\n")
    return home


def plugin_keys(hooks=PLUGIN_HOOKS, plugin=PLUGIN_ID):
    """Codex's state key for each of the plugin's own hooks: its id, the file, the event, the group and the hook. The watcher
    of an idle chat, which Codex is never given, came long after the releases that left such keys."""
    return [f"{plugin}:hooks/hooks.json:{setup.doctor._snake(event)}:{gi}:{hi}" for event, groups in hooks["hooks"].items()
            for gi, group in enumerate(groups) for hi, hook in enumerate(group["hooks"]) if not hook.get("asyncRewake")]


def switched(keys) -> str:
    """config.toml's tables as 5.40.0's setup wrote them to switch the plugin's copies off: a header and a switch, each
    line marked as setup's."""
    return "".join(f'[hooks.state."{key}"]  {MARK}\nenabled = false  {MARK}\n\n' for key in keys)


@pytest.mark.parametrize("recorded", [True, False])
def test_uninstall_removes_only_earlier_setups_marked_switches(tmp_path, monkeypatch, recorded):
    whole = plugin_keys()[0]
    other = "another-plugin@another-market:hooks/hooks.json:stop:0:0"
    example = f'example = """\n[hooks.state."{whole}"]  {MARK}\nenabled = false  {MARK}\n"""\n'
    personal = f'[hooks.state."{whole}"]\n# chosen by the user\nuser_value = "keep"\n'
    untouched = switched([other]) + f'[hooks.state."{plugin_keys()[-1]}"]\nenabled = false\n'
    untouched += f'[hooks.state."{plugin_keys()[1]}"]  {MARK}\nenabled = true  {MARK}\n'
    original = example + personal + f'enabled = false  {MARK}\n' + switched([CORE_KEY]) + untouched
    home = codex_home(tmp_path, monkeypatch, config=None)
    (home / "config.toml").write_bytes(original.replace("\n", "\r\n").encode())
    if recorded:
        setup.codex_hooks(setup.REPO, cleanup=False)
    before = files(home)
    preview = setup.remove_codex_hooks(dry_run=True)
    assert files(home) == before
    assert any("2" in line and "switch" in line for line in preview)
    setup.remove_codex_hooks()
    expected = example + personal + "\n" + untouched
    assert (home / "config.toml").read_bytes() == expected.replace("\n", "\r\n").encode()
    finished = files(home)
    setup.remove_codex_hooks()
    assert files(home) == finished


def plugin_folder(folder: Path, hooks: dict, manifest: dict = None) -> Path:
    """A plugin folder as Codex holds it: its hooks/hooks.json and its Codex manifest, which declares no hooks (A47)
    unless `manifest` says otherwise."""
    (folder / "hooks").mkdir(parents=True)
    (folder / ".codex-plugin").mkdir()
    (folder / "hooks" / "hooks.json").write_text(json.dumps(hooks))
    (folder / ".codex-plugin" / "plugin.json").write_text(json.dumps({"name": "synthesis-skills", "version": "5.41.0", "hooks": {}}
                                                                      if manifest is None else manifest))
    return folder


def hook_state(home):
    return (setup.doctor.read_toml((home / "config.toml").read_text()).get("hooks") or {}).get("state") or {}


def declared(home):
    return json.loads((home / "hooks.json").read_text())["hooks"]


def files(home):
    return {p.name: p.read_bytes() for p in home.iterdir() if p.is_file()}


def backups():
    folder = setup.install._home() / "backups"
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


def test_setup_declares_the_plugins_four_hooks_in_codexs_own_file(tmp_path, monkeypatch):
    mine = {"type": "command", "command": "/usr/local/bin/notify", "timeout": 3}
    home = codex_home(tmp_path, monkeypatch, config='model = "gpt-5"\n\n[features]\nhooks = true\n',
                      hooks={"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [mine]}], "Notification": [{"hooks": [mine]}]}})
    lines = setup.codex_hooks(setup.REPO)
    found = declared(home)
    assert found["PreToolUse"][0] == {"matcher": "Bash", "hooks": [mine]}            # the person's own, kept where they were
    assert found["Notification"] == [{"hooks": [mine]}]
    for event, groups in PLUGIN_HOOKS["hooks"].items():
        groups = [g for g in groups if not g["hooks"][0].get("asyncRewake")]  # what wakes an idle chat is Claude Code's alone
        ours = found[event][-len(groups):]
        assert len(found[event]) == len(groups) + (event == "PreToolUse")
        if event == "SessionStart":  # the plugin's names its own folder so a first run can install the runtime; setup has
            assert ours == [{**g, "hooks": [{**h, "command": f"{STABLE} session-start"} for h in g["hooks"]]} for g in groups]
        else:                        # installed it, so the user-level one calls the stable path alone; each other is the
            assert ours == groups    # plugin's own
    assert (home / "config.toml").read_text() == 'model = "gpt-5"\n\n[features]\nhooks = true\n'  # no switch: nothing to switch
    assert any("Codex's Settings > Hooks" in line for line in lines)                 # approved once, there, by the person


def test_a_second_run_changes_nothing(tmp_path, monkeypatch):
    home = codex_home(tmp_path, monkeypatch, config="[features]\nhooks = true\n" + switched(plugin_keys()))
    setup.codex_hooks(setup.REPO)
    before, kept = files(home), backups()
    lines = setup.codex_hooks(setup.REPO)
    assert files(home) == before and backups() == kept
    assert lines and all("already" in line for line in lines)


def test_setup_takes_out_what_synthesis_left_for_the_plugins_copies_and_nothing_of_the_persons(tmp_path, monkeypatch):
    """The plugin's Codex manifest declares no hooks, so nothing reads what config.toml keeps for its copies: the switches
    5.40.0's setup wrote (its own tables, and its line in a table Codex had made), the approvals Codex recorded for them,
    older ones of 4.x's, and the core's. Setup takes those out, header and keys, and leaves every other line as it was:
    the person's settings and comments, their other plugins' hook state, each approval of a user-level hook, and a
    string that only looks like such a table."""
    user = f"{os.path.realpath(tmp_path / 'codex-home')}/hooks.json:pre_tool_use:0:0"
    head = ('model = "gpt-5"\ninstructions = """\n[hooks.state."synthesis-skills@synthesis-engineering:hooks/hooks.json:stop:0:0"]\n'
            'enabled = false\n"""\n\n[features]\nhooks = true\n\n[hooks.state]\n\n')
    held = plugin_keys()[0]
    leftovers = (switched(plugin_keys()[1:]) +
                 f'[hooks.state."{held}"]\nenabled = false  {MARK}\ntrusted_hash = "sha256:aa"\n# the person\'s note in it\n'
                 'trusted_content_hash = "sha256:bb"\n\n'
                 f'[hooks.state."{PLUGIN_ID}:hooks/hooks.json:pre_tool_use:1:0"]\ntrusted_hash = "sha256:cc"\n\n'
                 f'[hooks.state."{CORE_KEY}"]  {MARK}\nenabled = false  {MARK}\n\n')
    theirs = (f'[hooks.state."{user}"]\ntrusted_hash = "sha256:dd"\n\n'
              '[hooks.state."other@market:hooks/hooks.json:stop:0:0"]\nenabled = false\n\n[mcp_servers.x]\ncommand = "x"\n')
    home = codex_home(tmp_path, monkeypatch, config=head + leftovers + theirs)
    lines = setup.codex_hooks(setup.REPO)
    text = (home / "config.toml").read_text()
    assert text == head + "# the person's note in it\n" + theirs                     # each table whole, its comment kept
    assert set(hook_state(home)) == {user, "other@market:hooks/hooks.json:stop:0:0"}
    assert any("6 of synthesis's" in line and "config.toml" in line for line in lines)
    assert len(backups()) == 1 and backups()[0].startswith("codex-config.toml")   # the file as it was, kept


def test_setup_declares_nothing_from_a_plugin_that_still_ships_codex_its_copies_and_names_the_pinned_ref(tmp_path, monkeypatch):
    """Review round 1 of A47, S2: install_plugin keeps a marketplace's pinned ref, so the plugin Codex holds can be an
    older one whose Codex manifest still loads its copies. Declaring from it, and taking out the switches 5.40.0's setup
    wrote for those copies, would have Codex list them for review again, and run each call twice once approved. So setup
    declares nothing, keeps the copies' state as it is, and names the ref the marketplace is pinned to."""
    earlier = json.loads(json.dumps(PLUGIN_HOOKS))
    for event, arg in setup.doctor.EVENTS.items():  # 5.40.0's commands, which named the plugin's folder after the event
        for handler in earlier["hooks"][event][0]["hooks"]:
            if event != "SessionStart":
                handler["command"] = handler["command"].replace(f" {arg}", f' {arg} "${{CLAUDE_PLUGIN_ROOT}}"', 1)
    config = ('[marketplaces.synthesis-engineering]\nsource = "https://github.com/synthesisengineering/synthesis-skills"\n'
              'ref = "v5.40.0"\n\n' + switched(plugin_keys()))
    home = codex_home(tmp_path, monkeypatch, config=config, hooks={"hooks": USER_HOOKS})
    old = plugin_folder(home / "plugins" / "cache" / "synthesis-engineering" / "synthesis-skills" / "5.40.0", earlier,
                        {"name": "synthesis-skills", "version": "5.40.0"})
    before = files(home)
    with pytest.raises(setup.SetupError, match="v5.40.0") as refused:
        setup.codex_hooks(old)
    assert files(home) == before and backups() == []
    assert '"hooks": {}' in str(refused.value) and "5.40.0" in str(refused.value)
    assert "--ref stable" in str(refused.value)


def pin_fixture(tmp_path, monkeypatch, current, held="5.40.0", fetched="5.41.0"):
    """Codex's own listing changes only after plugin add. Both versions' real manifests live in the test cache."""
    config = (f'[marketplaces.synthesis-engineering]\nref = "{current}"\n\n' if current else "") + switched(plugin_keys())
    home = codex_home(tmp_path, monkeypatch, config=config, hooks={"hooks": USER_HOOKS})
    cache = home / "plugins" / "cache" / setup.MARKETPLACE / setup.PLUGIN
    for version in ["5.40.0", "5.41.0"]:
        manifest = {"name": setup.PLUGIN, "version": version}
        if version == "5.41.0":
            manifest["hooks"] = {}
        plugin_folder(cache / version, PLUGIN_HOOKS, manifest)

    def responses(version):
        listing = {"installed": [{**CODEX_ENTRY, "version": version}] if version else [], "available": []}
        return {"--version": (0, "codex-cli 0.173.0"), LIMITED: (0, listing), WHOLE: (0, listing), "plugin": (0, "{}")}

    binary, log = fake_cli(tmp_path, "codex", responses(held))
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: binary if name == "codex" else None)
    monkeypatch.setattr(setup, "install_runtime", lambda *a: ["fixture runtime ready"])
    original = setup.run

    def run(argv, *args, **kwargs):
        result = original(argv, *args, **kwargs)
        if argv[1:3] == ["plugin", "add"] and not result.returncode:
            (tmp_path / "codex.json").write_text(json.dumps(responses(fetched)))
        return result

    monkeypatch.setattr(setup, "run", run)
    return home, log


@pytest.mark.parametrize("current,requested", [("v5.40.0", []), ("stable", ["--ref", "v5.40.0"])])
def test_preview_and_real_setup_stop_before_touching_a_guard_on_an_incompatible_pin(tmp_path, monkeypatch, capsys, current, requested):
    home, log = pin_fixture(tmp_path, monkeypatch, current)
    main = ["plugin", "--clients", "codex", "--no-input", *requested]
    before, tree = files(home), home_tree()
    monkeypatch.setattr(setup, "install_runtime", lambda *a: pytest.fail("changed the runtime before checking the pin"))
    for extra in [["--dry-run"], []]:
        assert setup.main(main + extra) == 1
        out = capsys.readouterr().out
        assert "pin v5.40.0 predates v5.41.0" in out and "--ref stable --dry-run" in out and setup.RESTART not in out
        assert files(home) == before and home_tree() == tree and backups() == []
    assert all(call.startswith("plugin list") for call in calls(log))


@pytest.mark.parametrize("current,ref,held,expected", [
    ("stable", "", "5.40.0", "stable will supply are unknown"), ("main", "", "5.40.0", "main will supply are unknown"),
    ("v5.40.0", "stable", "5.40.0", "stable will supply are unknown"),
    ("v5.40.0", "v5.41.0", "5.40.0", "tag v5.41.0 selects version 5.41.0"),
    ("v5.40.0", "", None, "stable will supply are unknown"), (None, "", "5.40.0", "existing marketplace ref (unknown)"),
])
def test_setup_previews_the_effective_ref_then_checks_the_release_actually_installed(tmp_path, monkeypatch, capsys, current, ref, held, expected):
    home, log = pin_fixture(tmp_path, monkeypatch, current, held)
    main = ["plugin", "--clients", "codex", "--no-input", *(["--ref", ref] if ref else [])]
    before, tree = files(home), home_tree()
    assert setup.main(main + ["--dry-run"]) == 0
    preview = capsys.readouterr().out
    assert expected in preview and "until Codex fetches" in preview and preview.rstrip().endswith("Dry run: nothing was changed.")
    assert "codex hooks: would declare" not in preview and "codex hooks: would take" not in preview
    assert files(home) == before and home_tree() == tree and all(call.startswith("plugin list") for call in calls(log))
    assert setup.main(main) == 0
    done = capsys.readouterr().out
    assert "5.41.0" in done and set(declared(home)) == set(USER_HOOKS) and MARK not in (home / "config.toml").read_text()
    if ref:
        assert f"plugin marketplace add {setup.SOURCE} --ref {ref} --json" in calls(log)


def test_an_installed_matching_immutable_tag_can_preview_its_exact_hooks(tmp_path, monkeypatch, capsys):
    home, log = pin_fixture(tmp_path, monkeypatch, "v5.41.0", held="5.41.0")
    before, tree = files(home), home_tree()
    assert setup.main(["plugin", "--clients", "codex", "--no-input", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "already declared" in out and "codex hooks: would take" in out and "until Codex fetches" not in out
    assert files(home) == before and home_tree() == tree and all(call.startswith("plugin list") for call in calls(log))


@pytest.mark.parametrize("ref,fetched,problem", [
    ("stable", "5.40.0", "still has Codex load its own copies"), ("v5.42.0", "5.41.0", "Codex lists synthesis-skills version 5.41.0"),
    ("stable", "5.42.0", "did not identify a readable installed plugin folder"),
])
def test_an_unusable_or_unverified_incoming_plugin_leaves_the_working_guard_intact(tmp_path, monkeypatch, capsys, ref, fetched, problem):
    home, _ = pin_fixture(tmp_path, monkeypatch, "v5.40.0", fetched=fetched)
    before = (home / "hooks.json").read_bytes()
    assert setup.main(["plugin", "--clients", "codex", "--no-input", "--ref", ref]) == 1
    assert problem in capsys.readouterr().out and (home / "hooks.json").read_bytes() == before
    assert MARK in (home / "config.toml").read_text() and not setup.paths.codex_hooks_record().exists()


def test_an_explicit_hook_folder_refuses_its_old_manifest_in_dry_run_too(tmp_path, monkeypatch, capsys):
    home, _ = pin_fixture(tmp_path, monkeypatch, "v5.40.0")
    old = home / "plugins" / "cache" / setup.MARKETPLACE / setup.PLUGIN / "5.40.0"
    before, tree = files(home), home_tree()
    assert setup.main(["codex-hooks", "--plugin-root", str(old), "--dry-run"]) == 1
    assert '"hooks": {}' in capsys.readouterr().out and files(home) == before and home_tree() == tree


def test_a_floating_preview_can_report_an_existing_unreadable_hooks_file(tmp_path, monkeypatch, capsys):
    home, log = pin_fixture(tmp_path, monkeypatch, "stable")
    (home / "hooks.json").write_text("{")
    before = files(home)
    assert setup.main(["plugin", "--clients", "codex", "--no-input", "--dry-run"]) == 1
    assert "Codex would not read" in capsys.readouterr().out and files(home) == before
    assert all(call.startswith("plugin list") for call in calls(log))


def test_a_tag_install_checks_the_manifest_inside_the_folder_codex_lists(tmp_path, monkeypatch, capsys):
    home, _ = pin_fixture(tmp_path, monkeypatch, "stable")
    manifest = home / "plugins" / "cache" / setup.MARKETPLACE / setup.PLUGIN / "5.41.0" / ".codex-plugin" / "plugin.json"
    manifest.write_text(json.dumps({"name": setup.PLUGIN, "version": "5.42.0", "hooks": {}}))
    before = (home / "hooks.json").read_bytes()
    assert setup.main(["plugin", "--clients", "codex", "--ref", "v5.41.0", "--no-input"]) == 1
    assert "installed manifest does not identify synthesis-skills 5.41.0" in capsys.readouterr().out
    assert (home / "hooks.json").read_bytes() == before and MARK in (home / "config.toml").read_text()


@pytest.mark.parametrize("ref", ["stable", "main", None])
def test_a_plugin_that_predates_this_release_on_stable_or_main_is_named_with_the_step_that_brings_it_current(
        tmp_path, monkeypatch, ref):
    """Review round 2 of A47, open item 2: on stable or main, where a run from a checkout ahead of stable or an upgrade
    that did not take leaves the older plugin, "pinned to stable: run this again with --ref stable" told the person to do
    what they had done. There the plugin predates this release, and the step that brings it current is named."""
    config = (f'[marketplaces.synthesis-engineering]\nsource = "https://github.com/synthesisengineering/synthesis-skills"\n'
              f'ref = "{ref}"\n\n' if ref else "") + switched(plugin_keys())
    home = codex_home(tmp_path, monkeypatch, config=config)
    old = plugin_folder(home / "plugins" / "cache" / "synthesis-engineering" / "synthesis-skills" / "5.40.0", PLUGIN_HOOKS,
                        {"name": "synthesis-skills", "version": "5.40.0"})
    before = files(home)
    with pytest.raises(setup.SetupError) as refused:
        setup.codex_hooks(old)
    said = str(refused.value)
    assert files(home) == before and "predates this release" in said and "--ref" not in said and "pinned" not in said
    assert "codex plugin marketplace upgrade synthesis-engineering" in said and "codex plugin add synthesis-skills@synthesis-engineering" in said


def test_setup_takes_the_fingerprint_codex_pinned_for_the_plugins_copies_to_the_backups(tmp_path, monkeypatch):
    home = codex_home(tmp_path, monkeypatch, config="")
    pinned = {plugin: setup.codex.codex_trust_baseline(home, plugin) for plugin in (PLUGIN_ID, "synthesis-skills-core@synthesis-collections",
                                                                                    "other@market")}
    for path in pinned.values():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("sha256:" + "0" * 64)
    lines = setup.codex_hooks(setup.REPO)
    assert not pinned[PLUGIN_ID].exists() and not pinned["synthesis-skills-core@synthesis-collections"].exists()
    assert pinned["other@market"].read_text() == "sha256:" + "0" * 64                # another plugin's, untouched
    assert sum(name.startswith("codex-hook-trust") for name in backups()) == 2 and any(".hook-trust" in line for line in lines)


@pytest.mark.parametrize("hooks", [
    "{not json",
    '{"hooks": {}, "version": 1}',                                     # Codex reads only hooks and description there
    '{"hooks": {"Stop": {"hooks": []}}}',                              # an event holds a list of groups
    '{"hooks": {"Stop": [{"hooks": [{"type": "http", "url": "x"}]}]}}',  # a type Codex does not know: it reads none
    '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "x", "timeout": "5"}]}]}}',
    '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "x", "onFailure": "stop"}]}]}}',  # 0.173 refuses it
])
def test_a_hooks_file_codex_would_not_read_is_refused_and_nothing_changes(tmp_path, monkeypatch, hooks):
    home = codex_home(tmp_path, monkeypatch, config="[features]\nhooks = true\n" + switched(plugin_keys()), hooks=hooks)
    before = files(home)
    with pytest.raises(setup.SetupError, match="nothing was changed"):
        setup.codex_hooks(setup.REPO)
    assert files(home) == before and backups() == []


@pytest.mark.parametrize("config", [
    "[hooks.state\nenabled = false\n",                                       # a table header that never closes
    'model = "gpt-5"\nthis is not toml\n',
    "[a]\nx = 1\n[a]\ny = 2\n",                                              # a table defined twice
    'x = ["never closed",\n',
    '[hooks]\nstate = { "other@x:hooks/hooks.json:stop:0:0" = { enabled = false } }\n',  # R1-1 1: state inline under [hooks]
    'model = "gpt-5"\nhooks = { state = {} }\n',                                       # R1-1 3: hooks itself inline
    'hooks.state = { "other@x:hooks/hooks.json:stop:0:0" = { enabled = false } }\n',    # R1-1 1: inline through a dotted key
])
def test_a_config_toml_setup_cannot_edit_leaves_it_as_it_is_and_the_declaration_is_written_all_the_same(tmp_path, monkeypatch,
                                                                                                         config):
    """Review round 1 of A47, S3: the declaration waited on taking the plugin's old entries out of config.toml, so a
    config.toml setup cannot read or edit (R1-1, R1-16 of 5.21.0) left Codex with no guard and every later release not
    complete. The declaration is written on its own; config.toml is left as it is, and a note says why."""
    home = codex_home(tmp_path, monkeypatch, config=config)
    lines = setup.codex_hooks(setup.REPO)
    assert set(declared(home)) == set(PLUGIN_HOOKS["hooks"]) and (home / "config.toml").read_text() == config
    assert any(str(home / "config.toml") in line and "stand" in line for line in lines)


def test_a_config_toml_setup_cannot_read_as_text_is_left_as_it_is_and_said(tmp_path, monkeypatch):
    """S3: a config.toml that is not UTF-8 text is no file setup can edit: it stays as it is, a note says so, and the
    declaration is written all the same."""
    home = codex_home(tmp_path, monkeypatch, config=None)
    (home / "config.toml").write_bytes(b'model = "gpt-5"\n# \xff\xfe\n')
    lines = setup.codex_hooks(setup.REPO)
    assert set(declared(home)) == set(PLUGIN_HOOKS["hooks"]) and (home / "config.toml").read_bytes().endswith(b"\xff\xfe\n")
    assert any("cannot read" in line and str(home / "config.toml") in line and "stands" in line for line in lines)


def _codex_cli(tmp_path, monkeypatch, version="codex-cli 0.171.0-alpha.13.2"):
    entry = {**CODEX_ENTRY, "version": "5.41.0"}
    plugin_folder(setup.paths.codex_home() / "plugins" / "cache" / setup.MARKETPLACE / setup.PLUGIN / entry["version"], PLUGIN_HOOKS)
    binary, log = fake_cli(tmp_path, "codex", {"--version": (0, version + "\n"),
                                               LIMITED: (0, {"installed": [entry], "available": []}), "plugin": (0, "{}")})
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: binary if name == "codex" else None)
    monkeypatch.setattr(setup, "configured_ref", lambda client: "stable")
    return binary


def test_the_plugin_command_declares_them_for_every_codex_install_with_no_option(tmp_path, monkeypatch, capsys):
    home = codex_home(tmp_path, monkeypatch, config="[features]\nhooks = true\n" + switched(plugin_keys()))
    binary = _codex_cli(tmp_path, monkeypatch)
    assert setup.main(["plugin", "--no-input", "--clients", "codex"]) == 0
    assert set(declared(home)) == set(PLUGIN_HOOKS["hooks"]) and "Codex's Settings > Hooks" in capsys.readouterr().out
    assert MARK not in (home / "config.toml").read_text()                             # the old switches gone with it
    assert setup.main(["plugin", "--no-input", "--clients", "codex"]) == 0             # a run again keeps them
    assert set(declared(home)) == set(PLUGIN_HOOKS["hooks"])
    for gone in ("--codex-user-hooks", "--no-codex-user-hooks"):                      # no option to turn them on or off
        with pytest.raises(SystemExit):
            setup.main(["plugin", "--no-input", "--clients", "codex", gone])
    assert setup.install_plugin("codex", binary) == "codex: updated synthesis-skills 5.41.0"   # the release script's update


WAITS = ("This changes the synthesis runtime from 5.40.0 to 5.41.0. That runtime is what the guard runs, so it changes "
         "only on the principal's word: show them this exact install and ask them to type approve 1a2b3c")


@pytest.mark.parametrize("state", ["runtime runs", "older plugin", "no runtime"])
def test_where_the_runtimes_move_waits_for_the_code_only_codexs_guard_is_declared_on_the_runtime_that_runs(
        tmp_path, monkeypatch, capsys, state):
    """Review round 2 of A47, open item 1, as ruled: over an installed runtime the install waits for the principal's code,
    and the stop it raised skipped the Codex declaration, so a Codex install made before this release ran no guard until
    the person typed the code and ran the step again. Where the installed runtime's stable hook is in place, the four are
    declared from the plugin Codex holds and run that runtime meanwhile, and nothing else is done: no plugin installed in
    any harness (one newer than the runtime fails the doctor, and Muse would ask for its approval again before the code),
    no other Codex setting, the old copies' entries left for the run after the code; then the wait is said as before. A
    plugin that still loads its own hooks is refused as ever, its copies the guard; with no runtime in place, nothing."""
    config = "[features]\nhooks = true\n" + switched(plugin_keys())
    home = codex_home(tmp_path, monkeypatch, config=config)
    if state == "no runtime":
        (Path.home() / ".synthesis" / "v5" / "bin" / "synthesis-hook").unlink()
    plugin_folder(home / "plugins" / "cache" / "synthesis-engineering" / "synthesis-skills" / "5.0.0", PLUGIN_HOOKS,
                  {"name": "synthesis-skills", "version": "5.0.0"} if state == "older plugin" else None)
    codex, codex_log = fake_cli(tmp_path, "codex", {"--version": (0, "codex-cli 0.171.0-alpha.13.2\n"),
                                                    LIMITED: (0, {"installed": [CODEX_ENTRY], "available": []}), "plugin": (0, "{}")})
    claude, claude_log = fake_cli(tmp_path, "claude", {"plugin": (0, "[]")})
    muse, muse_log = fake_cli(tmp_path, "muse", {"plugins": (0, "{}")})
    monkeypatch.setattr(setup.doctor, "find_client", {"codex": codex, "claude": claude, "muse": muse}.get)
    monkeypatch.setattr(setup, "configured_ref", lambda client: "stable")

    def waiting(git_hooks, session=None):
        raise setup.install.Unapproved(WAITS)
    monkeypatch.setattr(setup, "install_runtime", waiting)
    assert setup.main(["plugin", "--no-input", "--clients", "claude,codex,muse"]) == 1
    out = capsys.readouterr().out
    assert f"stopped: {WAITS}" in out and (home / "config.toml").read_text() == config
    assert calls(claude_log) == [] and calls(muse_log) == []                     # no plugin installed beside the declaration
    assert not [call for call in calls(codex_log) if call.startswith(("plugin add", "plugin marketplace", "plugin remove"))]
    if state == "runtime runs":
        assert set(declared(home)) == set(PLUGIN_HOOKS["hooks"]) and out.index("codex hooks: declare") < out.index("stopped:")
    else:
        assert not (home / "hooks.json").exists() and "codex hooks: declare" not in out
        assert ('"hooks": {}' in out) == (state == "older plugin")


def test_a_file_the_command_cannot_parse_stops_the_step_and_the_step_changes_nothing(tmp_path, monkeypatch, capsys):
    """The step leaves both files as it found them; Codex's own settings still run beside it (review round 1 of
    5.21.0, R1-19: a refusal there had skipped them)."""
    home = codex_home(tmp_path, monkeypatch, config="[features]\nhooks = true\n", hooks="{not json")
    _codex_cli(tmp_path, monkeypatch)
    assert setup.main(["plugin", "--no-input", "--clients", "codex"]) == 1
    assert "nothing was changed" in capsys.readouterr().out
    assert (home / "hooks.json").read_text() == "{not json"


def test_uninstall_takes_out_exactly_what_setup_declared(tmp_path, monkeypatch, capsys):
    """The declarations setup added go; the person's own hooks and settings stay byte for byte."""
    config = ('model = "gpt-5"\n\n[features]\nhooks = true\n\n[hooks.state."/x/hooks.json:stop:0:0"]\ntrusted_hash = "sha256:aa"\n\n'
              '[projects."/x"]\ntrust_level = "trusted"\n')
    hooks = json.dumps({"description": "mine", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "/bin/echo bye"}]}]}},
                       indent=2) + "\n"
    home = codex_home(tmp_path, monkeypatch, config=config, hooks=hooks)
    setup.codex_hooks(setup.REPO)
    assert setup.remove_codex_hooks() and files(home) == {"config.toml": config.encode(), "hooks.json": hooks.encode()}
    setup.codex_hooks(setup.REPO)
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: None)
    assert setup.main(["uninstall", "--clients", "codex"]) == 0
    assert files(home) == {"config.toml": config.encode(), "hooks.json": hooks.encode()}


def test_an_update_brings_the_declaration_up_to_date_in_its_place(tmp_path, monkeypatch):
    """A release that widens the shell hook's matcher (5.13.0 added shell_command) reaches the user-level copy at the
    next install, where the old one was, so the keys of the person's own hooks after it do not move."""
    earlier = json.loads(json.dumps(PLUGIN_HOOKS))
    earlier["hooks"]["PreToolUse"][0]["matcher"] = "Bash|exec_command"
    older = plugin_folder(tmp_path / "older", earlier)
    first = {"matcher": "Bash", "hooks": [{"type": "command", "command": "/usr/local/bin/notify"}]}
    home = codex_home(tmp_path, monkeypatch, hooks={"hooks": {"PreToolUse": [first]}})
    setup.codex_hooks(older)
    later = {"hooks": [{"type": "command", "command": "/usr/local/bin/audit"}]}
    data = json.loads((home / "hooks.json").read_text())
    data["hooks"]["PreToolUse"].append(later)                                         # one of the person's own after it
    (home / "hooks.json").write_text(json.dumps(data))
    lines = setup.codex_hooks(setup.REPO)                                             # what an install of the next release runs
    assert declared(home)["PreToolUse"] == [first, USER_HOOKS["PreToolUse"][0], later]
    assert any("PreToolUse" in line and "approve" in line and "again" in line for line in lines)


@pytest.mark.parametrize("version,stays", [("0.171.0-alpha.13.2", True), ("0.173.0", False), ("", False)])
def test_a_release_that_adds_the_guards_setting_keeps_an_approval_only_where_codex_hashes_the_guard_as_before(
        tmp_path, monkeypatch, version, stays):
    """5.21.0 adds "onFailure": "block" to the guard for Claude Code. Its install brings the user-level copy in step, and
    Codex reads it. A Codex before 0.173.0-alpha.3 hashes the guard as before, so the approval given earlier holds and
    setup does not ask for it again (Codex 0.167.0-alpha.4.1, 2026-11-14: the four trusted before that release and
    after it). From 0.173.0-alpha.3 Codex's hash covers the field (A54), so setup asks for it again, as it does where
    it cannot tell which Codex this is."""
    earlier = json.loads(json.dumps(PLUGIN_HOOKS))
    for handler in earlier["hooks"]["PreToolUse"][0]["hooks"]:
        handler.pop("onFailure", None)
    older = plugin_folder(tmp_path / "older", earlier)
    home = codex_home(tmp_path, monkeypatch, config="[features]\nhooks = true\n")
    setup.codex_hooks(older, version=version)
    before = declared(home)["PreToolUse"][0]
    lines = setup.codex_hooks(setup.REPO, version=version)                            # what an install of the release runs
    after = declared(home)["PreToolUse"][0]
    assert after == USER_HOOKS["PreToolUse"][0] and after["hooks"][0]["onFailure"] == "block"
    assert setup.doctor.codex_hooks_problem({"hooks": declared(home)}) == ""

    def hashed(group, codex):
        return setup.doctor.codex_hook_hash("PreToolUse", group.get("matcher"), group["hooks"][0], codex)
    assert hashed(after, "0.171.0-alpha.13.2") == hashed(before, "0.171.0-alpha.13.2")
    assert hashed(after, "0.173.0") != hashed(before, "0.173.0")
    if stays:
        assert lines and not any("approve" in line for line in lines)                # nothing to approve again,
        assert any("in step" in line and "approval" in line and "stays" in line for line in lines)  # and it says so
    else:
        assert any("PreToolUse" in line and "approve" in line and "again" in line for line in lines)
        assert not any("stays" in line for line in lines)


def test_setup_judges_whether_an_approval_stays_by_the_version_of_the_codex_it_installed_into(tmp_path, monkeypatch):
    """A54: whether Codex keeps its approval of a changed declaration is its own version's to say, so setup asks the
    Codex it installed into for its version, as the doctor does, and judges by it."""
    codex_home(tmp_path, monkeypatch, config="[features]\nhooks = true\n")
    _codex_cli(tmp_path, monkeypatch, "codex-cli 0.173.0")
    asked = []
    monkeypatch.setattr(setup, "codex_hooks", lambda root, dry_run=False, version="": asked.append(version) or [])
    setup.setup_plugins(["codex"], "", False)
    assert asked == ["0.173.0"]


def test_a_narrower_declaration_the_person_wrote_is_kept_and_setups_own_runs_beside_it(tmp_path, monkeypatch):
    """Review round 1 of 5.21.0, R1-2: a PreToolUse of the person's that leaves out `mcp__.*` and the rest guards only what
    it names. The plugin's own copy guarded the rest then; with no copy in Codex (A47) setup declares its own beside the
    person's, which it never edits, and says what the two do to an approved call and how to end it."""
    own = {"matcher": "Bash|Write|Edit", "hooks": [{"type": "command", "timeout": 5,
                                                    "command": '"${HOME}/.synthesis/v5/bin/synthesis-hook" pre-tool-use'}]}
    home = codex_home(tmp_path, monkeypatch, hooks={"hooks": {"PreToolUse": [own]}})
    lines = setup.codex_hooks(setup.REPO)
    assert declared(home)["PreToolUse"] == [own, USER_HOOKS["PreToolUse"][0]]
    assert any("PreToolUse" in line and "beside" in line and "edit" in line for line in lines)
    assert any("PreToolUse" in line and "held" in line and "approved" in line for line in lines)  # R2-8: what two copies do
    setup.remove_codex_hooks()
    assert declared(home)["PreToolUse"] == [own]                                      # never setup's to take out


def test_a_declaration_the_person_wrote_that_covers_the_plugins_is_kept_and_not_doubled(tmp_path, monkeypatch):
    guard = USER_HOOKS["PreToolUse"][0]["hooks"][0]  # the person's spelling of $HOME, the guard's own tail
    own = {**USER_HOOKS["PreToolUse"][0], "hooks": [{**guard, "command": guard["command"].replace("$HOME", "${HOME}", 1)}]}
    home = codex_home(tmp_path, monkeypatch, hooks={"hooks": {"PreToolUse": [own]}})
    lines = setup.codex_hooks(setup.REPO)
    assert declared(home)["PreToolUse"] == [own] and any("PreToolUse" in line and "kept" in line for line in lines)


def test_the_persons_own_text_in_codexs_hooks_file_comes_back_byte_for_byte(tmp_path, monkeypatch):
    hooks = json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "/bin/echo 'café ☕'"}]}]}},
                       indent=2, ensure_ascii=False) + "\n"
    home = codex_home(tmp_path, monkeypatch)
    (home / "hooks.json").write_text(hooks, encoding="utf-8")
    setup.codex_hooks(setup.REPO)
    assert "café ☕" in (home / "hooks.json").read_text(encoding="utf-8")   # as written, not as escapes
    setup.remove_codex_hooks()
    assert (home / "hooks.json").read_text(encoding="utf-8") == hooks


def test_a_dry_run_says_what_it_would_do_and_writes_nothing(tmp_path, monkeypatch):
    home = codex_home(tmp_path, monkeypatch, config="[features]\nhooks = true\n" + switched(plugin_keys()))
    before = files(home)
    lines = setup.codex_hooks(setup.REPO, dry_run=True)
    assert lines and all("would" in line for line in lines)
    assert files(home) == before and backups() == []


def test_the_references_say_where_codex_runs_the_guard_and_what_that_gives_up():
    for reference in (Path(setup.__file__).resolve().parents[1] / "references" / "harness-install.md",
                      setup.REPO / "skills" / "synthesis-agent-conformance" / "references" / "architecture.md"):
        text = " ".join(reference.read_text(encoding="utf-8").split())
        for said in ('"hooks": {}', "Settings > Hooks", "someone else's plugin", "hooks.json"):
            assert said in text, (reference.name, said)
        assert "--codex-user-hooks" not in text and "stands down" not in text, reference.name


# ---- review round 1 of 5.21.0: each finding's case, from its probe ---------------------------------------------

def parses(text):
    """Whether Codex can read this config.toml: the strict reader, and Python's own tomllib where it has one (3.11+)."""
    try:
        setup.doctor.read_toml(text, strict=True)
        import tomllib
        tomllib.loads(text)
    except ImportError:
        return True
    except ValueError:
        return False
    return True


@pytest.mark.parametrize("spelled", [f'hooks.state."{PLUGIN_ID}:hooks/hooks.json:stop:0:0".enabled = false',
                                     f'[hooks]\nstate."{PLUGIN_ID}:hooks/hooks.json:stop:0:0".enabled = false',
                                     f'[hooks.state]\n"{PLUGIN_ID}:hooks/hooks.json:stop:0:0".enabled = false',
                                     f"[hooks.state.'{PLUGIN_ID}:hooks/hooks.json:stop:0:0']\n'enabled' = false"])
def test_the_plugins_copy_state_however_spelled_is_taken_out(tmp_path, monkeypatch, spelled):
    """A dotted key, a key under [hooks] or [hooks.state], a literal string: each sets a copy's state as a table does."""
    home = codex_home(tmp_path, monkeypatch, config=f'model = "gpt-5"\n{spelled}\n[projects."/x"]\ntrust_level = "trusted"\n')
    setup.codex_hooks(setup.REPO)
    text = (home / "config.toml").read_text()
    assert parses(text) and PLUGIN_ID not in text and 'trust_level = "trusted"' in text and text.startswith('model = "gpt-5"\n')


def test_setup_writes_no_edit_of_config_toml_that_would_change_more_than_the_plugins_copy_state(tmp_path, monkeypatch):
    """What setup composes is read back before it is written: a misreading that would change any other line, or leave
    the file unreadable, reaches no file (R1-1), and the declaration is written all the same (S3)."""
    config = f'model = "gpt-5"\n{switched(plugin_keys())}[projects."/x"]\ntrust_level = "trusted"\n'
    for case, wrong in enumerate(('model = "gpt-5"\n', "[a]\nx = 1\n[a]\n")):    # a line of the person's gone; unreadable
        (tmp_path / str(case)).mkdir()
        home = codex_home(tmp_path / str(case), monkeypatch, config=config)
        monkeypatch.setattr(setup, "_without_plugin_state", lambda text, *, marked_only, wrong=wrong: (wrong, plugin_keys()))
        lines = setup.codex_hooks(setup.REPO)
        assert (home / "config.toml").read_text() == config and set(declared(home)) == set(PLUGIN_HOOKS["hooks"])
        assert any("without changing anything else" in line for line in lines)



def test_setup_keeps_why_its_cleanup_left_config_toml_for_the_doctor_and_forgets_it_once_one_goes_through(tmp_path,
                                                                                                         monkeypatch):
    """Review round 2 of A47, open item 4: the doctor's ok line names what clears the entries setup could not take out,
    so setup keeps the refusal's reason in its record of the declaration, and drops it once a cleanup goes through."""
    config = f'model = "gpt-5"\n{switched(plugin_keys())}'
    home = codex_home(tmp_path, monkeypatch, config=config)
    real, key = setup._without_plugin_state, setup.doctor.codex_hooks_key(home)
    monkeypatch.setattr(setup, "_without_plugin_state", lambda text, *, marked_only: ('model = "gpt-4"\n', plugin_keys()))
    setup.codex_hooks(setup.REPO)
    assert "without changing anything else" in setup.paths.read_json(setup.paths.codex_hooks_record())[key]["cleanup"]
    monkeypatch.setattr(setup, "_without_plugin_state", real)
    setup.codex_hooks(setup.REPO)
    record = setup.paths.read_json(setup.paths.codex_hooks_record())[key]
    assert "cleanup" not in record and record["groups"] and MARK not in (home / "config.toml").read_text()


def test_a_line_that_only_names_the_stable_hook_is_not_a_declaration(tmp_path, monkeypatch):
    """R1-2 (p03 K2): a log line of the person's that mentions the hook was taken for a PreToolUse declaration, the
    plugin's copy went off, and the doctor said ok with no PreToolUse guard running."""
    mention = {"matcher": PLUGIN_HOOKS["hooks"]["PreToolUse"][0]["matcher"], "hooks": [{"type": "command", "timeout": 5,
               "command": 'echo "skipped $HOME/.synthesis/v5/bin/synthesis-hook pre-tool-use" >> /tmp/log'}]}
    home = codex_home(tmp_path, monkeypatch, hooks={"hooks": {"PreToolUse": [mention]}})
    setup.codex_hooks(setup.REPO)
    assert declared(home)["PreToolUse"] == [mention, USER_HOOKS["PreToolUse"][0]]  # setup's own declares it


@pytest.mark.parametrize("failing", ["hooks.json", "the record", "config.toml", "the fingerprint"])
def test_a_write_that_fails_midway_puts_back_what_was_written_with_it(tmp_path, monkeypatch, failing):
    """R1-3 (p02 F, G): an immutable config.toml left hooks.json changed and a traceback. The declaration is written
    first, with setup's record of it, and the cleanup after it, config.toml and then the pinned fingerprint: a failure
    in the declaration puts it back and refuses; one in the cleanup puts the cleanup back, says so, and leaves the
    declaration written (S3)."""
    home = codex_home(tmp_path, monkeypatch, config="[features]\nhooks = true\n" + switched(plugin_keys()))
    pinned = setup.codex.codex_trust_baseline(home, PLUGIN_ID)
    pinned.parent.mkdir(parents=True)
    pinned.write_text("sha256:" + "0" * 64)
    before, real, record = files(home), setup._replace, setup.paths.codex_hooks_record()
    name = {"hooks.json": "hooks.json", "config.toml": "config.toml", "the fingerprint": pinned.name}.get(failing)

    def failing_replace(path, *a, **k):
        if Path(path).name == name:
            raise OSError("Operation not permitted")
        return real(path, *a, **k)
    monkeypatch.setattr(setup, "_replace", failing_replace)
    if failing == "the record":
        monkeypatch.setattr(setup.paths, "write_json", lambda *a, **k: (_ for _ in ()).throw(OSError("read-only")))
    if failing in ("hooks.json", "the record"):
        with pytest.raises(setup.SetupError, match="put back"):
            setup.codex_hooks(setup.REPO)
        assert files(home) == before and pinned.exists() and not record.exists()
        return
    lines = setup.codex_hooks(setup.REPO)
    assert set(declared(home)) == set(PLUGIN_HOOKS["hooks"]) and record.exists()
    assert (home / "config.toml").read_bytes() == before["config.toml"] and pinned.exists()
    assert any("put back" in line and "stands" in line for line in lines)


def test_uninstall_takes_codexs_user_level_declaration_out_with_the_runtime_whatever_clients_it_names(tmp_path, monkeypatch):
    """R1-4 (p08 U1): `uninstall --clients claude` removed the runtime and left Codex's declarations calling it."""
    home = codex_home(tmp_path, monkeypatch, config="")
    setup.codex_hooks(setup.REPO)
    gone = []
    monkeypatch.setattr(setup.install, "uninstall", lambda dry_run=False, codex_cleared=False, session=None: gone.append("runtime") or ["removed the runtime"])
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: None)
    assert setup.main(["uninstall", "--clients", "claude"]) == 0
    assert gone and not (home / "hooks.json").exists()


def test_uninstall_keeps_the_runtime_and_fails_when_it_cannot_take_the_declaration_out(tmp_path, monkeypatch, capsys):
    """R1-4 (p08 U2): a refusal was one printed line; the runtime went anyway and the exit code was 0."""
    home = codex_home(tmp_path, monkeypatch, config="")
    setup.codex_hooks(setup.REPO)
    (home / "hooks.json").write_text((home / "hooks.json").read_text() + "not json\n")
    gone, before = [], files(home)
    monkeypatch.setattr(setup.install, "uninstall", lambda dry_run=False, codex_cleared=False, session=None: gone.append("runtime") or ["removed the runtime"])
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: None)
    assert setup.main(["uninstall", "--clients", "claude,codex,muse"]) == 1
    assert gone == [] and files(home) == before and "runtime stays" in capsys.readouterr().out


def test_setup_keeps_each_files_mode(tmp_path, monkeypatch):
    """R1-7 (p02 D): a 0600 config.toml, which holds connector tokens, came back 0644."""
    home = codex_home(tmp_path, monkeypatch, config='model = "gpt-5"\n' + switched(plugin_keys()), hooks={"hooks": {}})
    for name in ("config.toml", "hooks.json"):
        os.chmod(home / name, 0o600)
    setup.codex_hooks(setup.REPO)
    assert [oct((home / name).stat().st_mode & 0o777) for name in ("config.toml", "hooks.json")] == ["0o600", "0o600"]


def test_setup_writes_through_a_symlink_to_its_target(tmp_path, monkeypatch):
    """R1-7 (p02 E): a symlinked config.toml or hooks.json became a regular file and the dotfiles copy went stale."""
    home = codex_home(tmp_path, monkeypatch, config=None)
    dot = tmp_path / "dotfiles"
    dot.mkdir()
    (dot / "config.toml").write_text('model = "gpt-5"\n' + switched(plugin_keys()))
    (dot / "hooks.json").write_text('{"hooks": {}}\n')
    for name in ("config.toml", "hooks.json"):
        (home / name).symlink_to(dot / name)
    setup.codex_hooks(setup.REPO)
    assert (home / "config.toml").is_symlink() and (home / "hooks.json").is_symlink()
    assert MARK not in (dot / "config.toml").read_text() and "PreToolUse" in (dot / "hooks.json").read_text()


def test_a_failed_replace_leaves_no_temporary_file_and_the_file_as_it_was(tmp_path, monkeypatch):
    """R1-7 (p02 F): a failed rename left `.config.toml.<pid>`, holding the token, readable beside it."""
    home = codex_home(tmp_path, monkeypatch, config='model = "gpt-5"\n')

    def refuse(*a, **k):
        raise OSError("read-only file system")
    monkeypatch.setattr(setup.os, "replace", refuse)
    with pytest.raises(setup.SetupError):
        setup.codex_hooks(setup.REPO)
    assert sorted(p.name for p in home.iterdir()) == ["config.toml"]
    assert (home / "config.toml").read_text() == 'model = "gpt-5"\n'


def test_setup_splits_config_toml_at_line_feeds_alone_and_keeps_its_line_endings(tmp_path, monkeypatch):
    """R1-10 (p04 L3, L3b, L2): splitlines() broke a value at U+2029, refused a U+2028 in a comment, and made CRLF LF."""
    value = 'developer_instructions = """\nfirst second third\n"""\n'
    home = codex_home(tmp_path, monkeypatch, config=value + switched(plugin_keys()))
    setup.codex_hooks(setup.REPO)
    assert (home / "config.toml").read_text(encoding="utf-8").startswith(value)
    (home / "config.toml").write_text('# note more\nmodel = "a b"\n' + switched(plugin_keys()), encoding="utf-8")
    setup.codex_hooks(setup.REPO)                                                     # read, not refused
    (home / "config.toml").write_bytes(b'model = "gpt-5"\r\n[features]\r\nhooks = true\r\n' +
                                       switched(plugin_keys()).replace("\n", "\r\n").encode())
    setup.codex_hooks(setup.REPO)
    raw = (home / "config.toml").read_bytes()
    assert raw.startswith(b'model = "gpt-5"\r\n[features]\r\nhooks = true\r\n') and raw.count(b"\n") == raw.count(b"\r\n")
    assert MARK.encode() not in raw


def test_a_comment_of_the_persons_beside_the_plugins_copy_state_stays(tmp_path, monkeypatch):
    """R1-11 (p04 L1): a comment below setup's last table went out with it."""
    home = codex_home(tmp_path, monkeypatch, config=switched(plugin_keys()) +
                      "# --- my MCP servers: keep the token out of git ---\n[mcp_servers.x]\ncommand = \"x\"\n")
    setup.codex_hooks(setup.REPO)
    text = (home / "config.toml").read_text()
    assert "my MCP servers" in text and parses(text) and PLUGIN_ID not in text


def test_a_group_of_the_persons_in_setups_words_with_settings_of_its_own_stays_theirs(tmp_path, monkeypatch):
    """R1-12 (p04 L4): setup knew its own by the command alone, so the person's matcher, timeout and message went."""
    mine = {"matcher": "Bash", "hooks": [{"type": "command", "command": '"$HOME/.synthesis/v5/bin/synthesis-hook" pre-tool-use',
                                          "timeout": 9, "statusMessage": "mine"}]}
    home = codex_home(tmp_path, monkeypatch, hooks={"hooks": {"PreToolUse": [mine]}})
    setup.codex_hooks(setup.REPO)
    assert declared(home)["PreToolUse"][0] == mine
    setup.remove_codex_hooks()
    assert declared(home)["PreToolUse"] == [mine]


def test_a_write_codex_makes_while_setup_edits_survives_and_setup_says_so(tmp_path, monkeypatch):
    """R1-13 (p04 L5): an approval Codex recorded between setup's read and its write was lost. It stays; setup leaves
    config.toml as Codex wrote it, says so, and the declaration is written all the same (S3)."""
    home = codex_home(tmp_path, monkeypatch, config='model = "gpt-5"\n' + switched(plugin_keys()))
    real = setup._without_plugin_state

    def racing(text, *, marked_only):
        with open(home / "config.toml", "a") as handle:
            handle.write('[hooks.state."/x/hooks.json:stop:0:0"]\ntrusted_hash = "sha256:approved-just-now"\n')
        return real(text, marked_only=marked_only)
    monkeypatch.setattr(setup, "_without_plugin_state", racing)
    lines = setup.codex_hooks(setup.REPO)
    assert "approved-just-now" in (home / "config.toml").read_text() and set(declared(home)) == set(PLUGIN_HOOKS["hooks"])
    assert any("changed while" in line for line in lines)


def test_a_refusal_of_the_step_keeps_the_install_line_and_codexs_settings(tmp_path, monkeypatch):
    """R1-19 (p14 O2): the step's refusal hid the install's own line and skipped Codex's settings for that run."""
    codex_home(tmp_path, monkeypatch, config="[features]\nhooks = true\n", hooks="{not json")
    _codex_cli(tmp_path, monkeypatch)
    ran = []
    monkeypatch.setattr(setup, "configure_codex", lambda dry_run=False: ran.append("configure_codex") or ["codex config: set"])
    lines, failed = setup.setup_plugins(["codex"], "", False)
    assert failed and any(line.startswith("codex: updated") for line in lines) and ran


def test_a_declaration_from_before_the_guards_failure_tail_is_brought_in_step_and_its_approval_asked_once_again(tmp_path, monkeypatch):
    """5.21.0's guard command ends so that a guard that cannot start or crashes is exit 2 with a reason, which Codex
    hashes: a user-level PreToolUse written before it is brought in step, and setup asks for its approval once again."""
    earlier = json.loads(json.dumps(PLUGIN_HOOKS))
    for handler in earlier["hooks"]["PreToolUse"][0]["hooks"]:
        handler.pop("onFailure", None)
        handler["command"] = f"{STABLE} pre-tool-use"
    older = plugin_folder(tmp_path / "older", earlier)
    home = codex_home(tmp_path, monkeypatch, config="[features]\nhooks = true\n")
    setup.codex_hooks(older)
    lines = setup.codex_hooks(setup.REPO)
    guard = declared(home)["PreToolUse"]
    assert guard == setup.doctor.codex_user_declaration(PLUGIN_HOOKS)["PreToolUse"] and "exit 2" in guard[0]["hooks"][0]["command"]
    assert any("PreToolUse" in line and "approve" in line and "again" in line for line in lines)
    assert not any("stays" in line for line in lines)


# ---- review round 2 of 5.21.0: each finding's case, from its probe ---------------------------------------------

HOOK_CALL = '"$HOME/.synthesis/v5/bin/synthesis-hook" pre-tool-use'
CALLS_NOT_AS_THE_PLUGINS = {"no tail": HOOK_CALL, "output discarded": HOOK_CALL + " >/dev/null 2>&1", "failure swallowed": HOOK_CALL + " || true",
                            "in the background": HOOK_CALL + " &"}
NO_CALL = {"quoted tilde": '"~/.synthesis/v5/bin/synthesis-hook" pre-tool-use',
           "single-quoted $HOME": "'$HOME/.synthesis/v5/bin/synthesis-hook' pre-tool-use"}


def persons_copy(pre_tool_use=None):
    """The plugin's declaration as a person wrote it into hooks.json by hand (not setup's: no record of it), its guard's
    command replaced where given."""
    own = json.loads(json.dumps(setup.doctor.codex_user_declaration(PLUGIN_HOOKS)))
    if pre_tool_use is not None:
        own["PreToolUse"][0]["hooks"][0]["command"] = pre_tool_use
    return own


@pytest.mark.parametrize("command", CALLS_NOT_AS_THE_PLUGINS.values())
def test_a_guard_of_the_persons_that_does_not_run_as_the_plugins_gets_setups_beside_it_and_says_so(tmp_path, monkeypatch, command):
    """R2-1 (q02): equal to the plugin's group but for what follows `synthesis-hook pre-tool-use`, it was taken as
    covering, and its deny never reached Codex, or a crash let the call through. Kept as written, with setup's own beside
    it (A47: no plugin copy guards the rest now). R2-8: the two it leaves are named, with what they do to an approved
    call."""
    home = codex_home(tmp_path, monkeypatch, hooks={"hooks": persons_copy(command)})
    lines = setup.codex_hooks(setup.REPO)
    assert declared(home)["PreToolUse"][0]["hooks"][0]["command"] == command          # kept as written
    assert declared(home)["PreToolUse"][1:] == USER_HOOKS["PreToolUse"]
    assert any("PreToolUse" in line and "beside" in line and "held" in line for line in lines)


@pytest.mark.parametrize("command", NO_CALL.values())
def test_a_guard_of_the_persons_that_sh_never_finds_is_no_declaration_and_setup_declares_its_own(tmp_path, monkeypatch, command):
    """R2-1 (q02): `"~/..."` and `'$HOME/...'` were taken for a call, though sh expands neither and finds no hook."""
    home = codex_home(tmp_path, monkeypatch, hooks={"hooks": persons_copy(command)})
    setup.codex_hooks(setup.REPO)
    guard = declared(home)["PreToolUse"]
    assert guard[0]["hooks"][0]["command"] == command and guard[1:] == USER_HOOKS["PreToolUse"]


def test_the_hooks_are_declared_only_once_the_runtime_they_run_is_in_place(tmp_path, monkeypatch):
    """R2-2 (q13): declared before the runtime, a declaration that runs a missing hook holds every guarded Codex call."""
    home = codex_home(tmp_path, monkeypatch, config=switched(plugin_keys()))
    (Path.home() / ".synthesis" / "v5" / "bin" / "synthesis-hook").unlink()
    before = files(home)
    with pytest.raises(setup.SetupError, match="runtime.*nothing was changed"):
        setup.codex_hooks(setup.REPO)
    assert files(home) == before


def test_a_runtime_install_that_fails_leaves_no_declaration_behind(tmp_path, monkeypatch, capsys):
    """R2-2 (q13): on a new Mac the plugin command declared first, then the runtime's install failed, and every guarded
    call in Codex was held."""
    home = codex_home(tmp_path, monkeypatch, config="[features]\nhooks = true\n")
    (Path.home() / ".synthesis" / "v5" / "bin" / "synthesis-hook").unlink()
    _codex_cli(tmp_path, monkeypatch)

    def failing(git_hooks, session=None):
        raise OSError("[Errno 28] No space left on device")
    monkeypatch.setattr(setup, "install_runtime", failing)
    assert setup.main(["plugin", "--no-input", "--clients", "codex"]) == 1
    assert not (home / "hooks.json").exists()


def test_uninstall_keeps_the_runtime_while_a_declaration_of_the_persons_still_runs_it(tmp_path, monkeypatch, capsys):
    """R2-2 (q10): setup kept the person's declarations, which call the stable hook, and the runtime went under them."""
    own = persons_copy()
    home = codex_home(tmp_path, monkeypatch, hooks={"hooks": own})
    setup.codex_hooks(setup.REPO)
    gone, before = [], files(home)
    monkeypatch.setattr(setup.install, "uninstall", lambda dry_run=False, codex_cleared=False, session=None: gone.append("runtime") or ["removed the runtime"])
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: None)
    assert setup.main(["uninstall", "--clients", "claude,codex,muse"]) == 1
    assert gone == [] and files(home) == before and "runtime stays" in capsys.readouterr().out


def test_setup_names_a_declaration_of_the_persons_beside_its_own_and_what_it_does_to_approvals(tmp_path, monkeypatch):
    """R2-8 (q01 D1): setup's Stop and a covering one of the person's; the next run said "already declared" while Stop ran
    twice, each copy spending or asking a code of its own."""
    home = codex_home(tmp_path, monkeypatch, config="")
    setup.codex_hooks(setup.REPO)
    data = json.loads((home / "hooks.json").read_text())
    data["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": '"${HOME}/.synthesis/v5/bin/synthesis-hook" stop', "timeout": 5}]})
    (home / "hooks.json").write_text(json.dumps(data, indent=2))
    lines = setup.codex_hooks(setup.REPO)
    assert any("Stop" in line and "twice" in line and "held" in line for line in lines)


def test_a_crlf_hooks_file_keeps_its_line_endings(tmp_path, monkeypatch):
    """R2-9 (q01 C1): hooks.json came back with LF line endings, against the notes' word that writes keep them."""
    text = json.dumps({"description": "mine", "hooks": {"PostToolUse": [{"hooks": [{"type": "command", "command": "echo mine"}]}]}},
                      indent=2).replace("\n", "\r\n") + "\r\n"
    home = codex_home(tmp_path, monkeypatch)
    (home / "hooks.json").write_bytes(text.encode())
    setup.codex_hooks(setup.REPO)
    raw = (home / "hooks.json").read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n")
    setup.remove_codex_hooks()
    assert (home / "hooks.json").read_bytes() == text.encode()


def test_the_setup_reference_says_what_covers_the_plugins_guard():
    """R2-9: it said "the same matcher and timeout", which R2-1 showed is not enough."""
    text = " ".join((Path(setup.__file__).resolve().parents[1] / "references" / "harness-install.md").read_text(encoding="utf-8").split())
    assert "the same group and command" in text and "the same matcher and timeout" not in text



def test_codex_hooks_declares_the_named_plugin_folders_hooks_and_nothing_else(monkeypatch, capsys, tmp_path):
    """A56: a release declares Codex's hooks with the setup of the runtime it installed, run as `setup.py codex-hooks
    --plugin-root <the Codex plugin folder it verified>` in a process of its own; the command does that alone, and a
    refusal exits 1 with setup's reason, for the release to name."""
    called = []
    monkeypatch.setattr(setup, "codex_hooks", lambda root, dry_run=False, version="", cleanup=True: called.append((root, dry_run))
                        or ["codex hooks: declared in ~/.codex/hooks.json"])
    monkeypatch.setattr(setup, "collections_wanted", lambda *a, **k: pytest.fail("codex-hooks asked for collections"))
    assert setup.main(["codex-hooks", "--plugin-root", str(tmp_path)]) == 0
    assert called == [(tmp_path, False)] and capsys.readouterr().out == "codex hooks: declared in ~/.codex/hooks.json\n"

    def refused(root, dry_run=False, version="", cleanup=True):
        raise setup.SetupError("codex hooks: Codex would not read ~/.codex/hooks.json (x), so nothing was changed")
    monkeypatch.setattr(setup, "codex_hooks", refused)
    assert setup.main(["codex-hooks", "--plugin-root", str(tmp_path)]) == 1
    assert capsys.readouterr().out == "codex hooks: Codex would not read ~/.codex/hooks.json (x), so nothing was changed\n"
    with pytest.raises(SystemExit):
        setup.main(["codex-hooks"])  # it names the folder it declares; there is no default


@pytest.fixture
def releasing(tmp_path, monkeypatch):
    """The step a release runs with the runtime it installed, on a Mac whose Codex config an earlier setup wrote."""
    codex = tmp_path / "codex"
    codex.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(codex))
    monkeypatch.setattr(setup, "codex_hooks", lambda root, dry_run=False, version="", cleanup=True: ["codex hooks: declared"])
    config = codex / "config.toml"
    config.write_text('project_doc_max_bytes = 98304\nproject_doc_fallback_filenames = ["CLAUDE.md"]\ndefault_permissions = "mine"\n\n'
                      '[features]\nhooks = true\n\n[permissions.mine]\nextends = ":workspace"\n[permissions.mine.filesystem]\n'
                      f'"{setup.paths.outbox()}" = "write"\n"{setup.paths.board()}" = "write"\n', encoding="utf-8")
    return config, lambda *more: setup.main(["codex-hooks", "--plugin-root", str(tmp_path), *more])


def test_a_release_lets_codexs_sandbox_write_the_places_it_adds(releasing, capsys):
    """H1: a release that gives sessions a new place for their records left Codex's sandbox refusing it, and its own closing
    doctor failing, until someone ran setup again on each Mac."""
    config, step = releasing
    before = config.read_text(encoding="utf-8")
    assert step("--dry-run") == 0 and config.read_text(encoding="utf-8") == before
    assert "would let it write" in capsys.readouterr().out
    assert step() == 0
    said, held = capsys.readouterr().out, setup.doctor.read_toml(config.read_text(encoding="utf-8"))
    assert said.startswith("codex hooks: declared\ncodex config: let it write ") and "sync-watermarks" in said
    rules = held["permissions"]["mine"]["filesystem"]
    assert rules == {str(place): "write" for place in setup.sandbox.places()} and all(p.exists() for p in setup.sandbox.places())
    home = setup.paths.home()
    assert setup.doctor.check_codex_board(held, setup.paths.board(), home / "approvals", setup.paths.outbox(), setup.sandbox.places()).status == "ok"
    after = config.read_text(encoding="utf-8")
    assert step() == 0 and capsys.readouterr().out == "codex hooks: declared\ncodex config: already set\n"
    assert config.read_text(encoding="utf-8") == after


@pytest.mark.parametrize("own", ['model = "x"\n', 'default_permissions = ":danger-full-access"\n',
                                 'default_permissions = "mine"\n[permissions.mine.filesystem]\n"/srv/work" = "write"\n'])
def test_a_release_leaves_a_codex_config_that_setup_gave_no_board(releasing, capsys, own):
    config, step = releasing
    config.write_text(own, encoding="utf-8")
    assert step() == 0 and capsys.readouterr().out == "codex hooks: declared\n" and config.read_text(encoding="utf-8") == own


def test_a_release_changes_nothing_else_of_codexs_settings(releasing, capsys):
    """What setup would set right is setup's to set: a release grants the places it adds and leaves the rest as it finds it."""
    config, step = releasing
    drifted = config.read_text(encoding="utf-8").replace("98304", "1000").replace("[features]\nhooks = true\n", "[features]\nhooks = false\n")
    config.write_text(drifted, encoding="utf-8")
    assert step() == 0
    after = config.read_text(encoding="utf-8")
    assert "sync-watermarks" in after and all(line in after.splitlines() for line in drifted.splitlines())
    held = setup.doctor.read_toml(after)
    assert held["project_doc_max_bytes"] == 1000 and held["features"] == {"hooks": False} and "sandbox_mode" not in held


def test_a_release_names_a_place_that_lies_behind_a_link_and_grants_none(releasing, capsys, tmp_path):
    """The hooks it had declared are named, then why the places were not granted, on one line. It is the person's own
    arrangement, which the doctor names too, so the release is no less complete for it."""
    config, step = releasing
    before = config.read_text(encoding="utf-8")
    (tmp_path / "synced").mkdir()
    setup.paths.home().mkdir(parents=True, exist_ok=True)
    (setup.paths.home() / "sync-watermarks").symlink_to(tmp_path / "synced")
    assert step() == 0 and config.read_text(encoding="utf-8") == before
    declared, why = capsys.readouterr().out.splitlines()
    assert declared == "codex hooks: declared" and why.startswith("codex config: ") and "sync-watermarks is a link" in why


@pytest.mark.parametrize("error", [OSError("hooks.json: Permission denied"), ValueError("'utf-8' codec can't decode byte 0xff")])
def test_codex_hooks_names_a_file_it_cannot_read_as_its_refusal(monkeypatch, capsys, tmp_path, error):
    """A56's review round 1, S3: a Codex hooks.json that cannot be read or decoded ended setup with a traceback, which
    the release named as a setup that could not start; it is a refusal like any other, said on one line."""
    def fails(root, dry_run=False, version="", cleanup=True):
        raise error
    monkeypatch.setattr(setup, "codex_hooks", fails)
    assert setup.main(["codex-hooks", "--plugin-root", str(tmp_path)]) == 1
    assert capsys.readouterr().out == f"codex hooks: {error}\n"


def test_the_tests_reach_no_harness_folder_the_shell_names(tmp_path):
    """A56's review round 2: the isolation fixture left CLAUDE_CONFIG_DIR as the shell set it, so these tests, run from a
    seat whose Claude folder is named that way, wrote the transcripts setting into that real folder's settings.json. Run
    one test that writes the setting with the shell naming a folder of its own: that folder stays empty."""
    real = tmp_path / "a-seats-claude-folder"
    real.mkdir()
    env = {**os.environ, "CLAUDE_CONFIG_DIR": str(real), "XDG_DATA_HOME": str(tmp_path / "data"),
           "SYNTHESIS_CLAUDE_DESKTOP_DIR": str(tmp_path / "desktop"),  # pytest found where this process found it: the
           "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}    # fixture's HOME moves a user site (CI's Apple Python)
    here = Path(__file__).resolve().parent
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(here / "test_onboarding_collections.py")
                           + "::test_core_alone_is_a_choice_and_installs_the_guard"], env=env, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout[-1500:]
    assert list(real.iterdir()) == [] and not (tmp_path / "data").exists() and not (tmp_path / "desktop").exists()


def test_a_hooks_file_that_is_no_utf8_is_refused_naming_it(tmp_path, monkeypatch):
    """A56's review round 2: a Codex hooks.json that is no UTF-8 was refused on one line that did not name the file."""
    codex = tmp_path / "codex"
    codex.mkdir()
    (codex / "hooks.json").write_bytes(b"\xff\xfe not json")
    monkeypatch.setenv("CODEX_HOME", str(codex))
    with pytest.raises(setup.SetupError, match=r"Codex would not read .*hooks\.json"):
        setup.codex_hooks(setup.REPO)


@pytest.mark.parametrize("selection", ["codex,dsh", "claudee", "", "muse,", "codex, ,muse"])
def test_explicit_client_selection_stops_before_onboarding_reads_state(selection, monkeypatch, capsys):
    def unexpected_read(*args, **kwargs):
        pytest.fail("invalid --clients reached the onboarding plan")

    monkeypatch.setattr(setup, "collections_wanted", unexpected_read)
    with pytest.raises(SystemExit) as stopped:
        setup.main(["plugin", "--no-input", "--dry-run", "--clients", selection])
    assert stopped.value.code == 2
    assert "--clients" in capsys.readouterr().err


def test_explicit_client_selection_for_the_adapter_names_its_own_profiles(monkeypatch, capsys):
    def unexpected_install(*args, **kwargs):
        pytest.fail("an ordinary-client selection reached the adapter installer")

    monkeypatch.setattr(setup, "install_dsh", unexpected_install)
    with pytest.raises(SystemExit) as stopped:
        setup.main(["dsh", "--no-input", "--dry-run", "--clients", "codex"])
    assert stopped.value.code == 2
    assert "desktop and web" in capsys.readouterr().err


def test_explicit_client_selection_visits_each_onboarding_app_once(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "synthesis"))
    monkeypatch.setattr(setup.doctor, "find_client", lambda name: name)
    seen = []

    def plan(clients, dry_run, seal):
        assert dry_run and seal
        seen.extend(clients)
        return ["sandbox plan"]

    monkeypatch.setattr(setup, "stage_sandbox", plan)
    assert setup.main(["sandbox", "--dry-run", "--no-input", "--clients", "codex, claude,codex"]) == 0
    assert seen == ["codex", "claude"]
