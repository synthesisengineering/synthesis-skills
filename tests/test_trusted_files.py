"""Exercise trusted-file policy with ordinary local files and Git branches.

The guard makes the decisions under test. Every file belongs to a temporary test directory.
"""
import subprocess

import pytest

from synthesis import guards, paths


@pytest.mark.parametrize("algorithm, width", [("sha1", 40), ("sha256", 64)])
def test_blob_id_matches_git_for_binary_content(tmp_path, algorithm, width):
    subprocess.run(["git", "init", "-q", "--object-format=" + algorithm], cwd=tmp_path, check=True)
    data = b"binary\x00\xff\n"
    file = tmp_path / "example.bin"
    file.write_bytes(data)
    expected = subprocess.check_output(["git", "hash-object", "--stdin"], cwd=tmp_path, input=data).decode().strip()
    assert guards._blob_now(str(file), width) == expected


@pytest.mark.parametrize("content, matches", [(b"value = 42\n", True), (b"value = 42\r\n", False), (b"", False)])
def test_runtime_copy_requires_complete_matching_bytes(tmp_path, monkeypatch, content, matches):
    original, reference = tmp_path / "copy.py", tmp_path / "runtime.py"
    original.write_bytes(content)
    reference.write_bytes(b"value = 42\n")
    monkeypatch.setattr(guards, "_runtime_copy", lambda path: str(reference))
    for key in ("codes", "ran"):
        monkeypatch.setitem(guards._CALL, key, {})
    assert guards._same_runtime_source(str(original), guards._python_text(str(original))) is matches


def _file_call(tool: str, path: str) -> dict:
    return {
        "Write": {"file_path": path, "content": "x: 1\n"},
        "Edit": {"file_path": path, "old_string": "example", "new_string": "other"},
        "MultiEdit": {"file_path": path, "edits": [{"old_string": "example", "new_string": "other"}]},
        "NotebookEdit": {"notebook_path": path, "new_source": "x", "cell_id": "c1"},
        "write_file": {"path": path, "content": "x: 1\n"},  # Muse's
        "edit_file": {"path": path, "find": "example", "replace": "other"},  # Muse's
        "apply_patch": {"input": f"*** Begin Patch\n*** Update File: {path}\n@@\n-a\n+b\n*** End Patch"},  # Codex's
    }[tool]


@pytest.fixture
def policy_files(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    folder = home / "policy"
    folder.mkdir()
    policy = folder / "policy.yaml"
    ledger = folder / "ledger.yaml"
    preferences = folder / "preferences.json"
    keys = folder / "keys.yaml"
    policy.write_text(f"config_version: 2\ndisclosure_ledger: '{ledger}'\n", encoding="utf-8")
    ledger.write_text("ledger_version: 1\nentities: {}\n", encoding="utf-8")
    preferences.write_text("{}\n", encoding="utf-8")
    keys.write_text("{}\n", encoding="utf-8")
    config = {
        "commit_policy": str(policy),
        "in_person_travel": {"preferences": str(preferences)},
        "judge": {"cloud": {"keys_file": str(keys)}},
    }
    files = {
        "commit-policy": policy,
        "disclosure-ledger": ledger,
        "travel-preferences": preferences,
        "judge-keys": keys,
    }
    return config, files


def test_registered_policy_files_and_an_explicit_ledger_setting(policy_files, tmp_path):
    config, files = policy_files
    assert paths.trusted_files(config) == {str(path): kind for kind, path in files.items()}
    alternate = tmp_path / "alternate.yaml"
    chosen = dict(config, disclosure_ledger=str(alternate))
    assert paths.trusted_files(chosen)[str(alternate)] == "disclosure-ledger"
    assert str(files["disclosure-ledger"]) not in paths.trusted_files(chosen)
    assert paths.trusted_files({}) == {}


@pytest.mark.parametrize("kind", ["commit-policy", "disclosure-ledger", "travel-preferences", "judge-keys"])
@pytest.mark.parametrize("tool", ["Write", "Edit", "MultiEdit", "NotebookEdit", "write_file", "edit_file", "apply_patch"])
@pytest.mark.parametrize("spelling", ["absolute", "relative", "home"])
def test_changes_to_configured_files_require_review_but_neighboring_files_do_not(policy_files, tmp_path, kind, tool, spelling):
    config, files = policy_files
    path = files[kind]
    spelling_of_path = {
        "absolute": str(path),
        "relative": str(path.relative_to(tmp_path)),
        "home": "~/" + str(path.relative_to(tmp_path / "home")),
    }[spelling]
    reason = guards.check(tool, _file_call(tool, spelling_of_path), config, cwd=str(tmp_path))
    assert reason and "approve" in reason.lower()
    assert guards.check("Read", {"file_path": str(path)}, config, cwd=str(tmp_path)) is None
    assert guards.check(tool, _file_call(tool, str(path.with_name("notes.txt"))), config, cwd=str(tmp_path)) is None


def test_selecting_a_git_revision_requires_review_only_when_it_changes_policy(policy_files, tmp_path):
    config, files = policy_files
    policy = files["commit-policy"]
    repo = policy.parent

    def run_git(*args):
        subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True)

    run_git("init", "-q", "-b", "main")
    run_git("add", ".")
    run_git("commit", "-qm", "Initial files")
    run_git("switch", "-qc", "documentation")
    (repo / "README.md").write_text("Notes\n", encoding="utf-8")
    run_git("add", "README.md")
    run_git("commit", "-qm", "Documentation")
    run_git("switch", "-qc", "policy-update", "main")
    policy.write_text(policy.read_text(encoding="utf-8") + "# revised\n", encoding="utf-8")
    run_git("commit", "-qam", "Policy update")
    run_git("switch", "-q", "main")

    for command in ("git status --short", "git log -1", "git diff", "git switch documentation",
                    "git merge --ff-only documentation", "git restore --source=documentation -- policy.yaml"):
        assert guards.check("Bash", {"command": command}, config, cwd=str(repo)) is None, command
    for command in ("git switch policy-update", "git merge --ff-only policy-update",
                    "git restore --source=policy-update -- policy.yaml"):
        reason = guards.check("Bash", {"command": command}, config, cwd=str(repo))
        assert reason and "approve" in reason.lower(), command
    assert subprocess.check_output(["git", "branch", "--show-current"], cwd=repo, text=True).strip() == "main"


def test_a_local_script_may_read_policy_and_write_an_ordinary_notes_file(policy_files, tmp_path):
    config, files = policy_files
    policy = files["commit-policy"]
    report = tmp_path / "report.txt"
    script = tmp_path / "report.py"
    script.write_text(
        f"from pathlib import Path\nPath({str(report)!r}).write_text(Path({str(policy)!r}).read_text())\n",
        encoding="utf-8",
    )
    assert guards.check("Bash", {"command": "python3 report.py"}, config, cwd=str(tmp_path)) is None
    assert not report.exists()


def test_the_hook_keeps_the_last_readable_policy_paths(policy_files, tmp_path, capsys):
    import json
    from synthesis import hook

    config, files = policy_files
    config_path = paths.home() / "config.json"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(config), encoding="utf-8")

    def submit(tool, details):
        hook.pre_tool_use({"tool_name": tool, "tool_input": details, "cwd": str(tmp_path)})
        return capsys.readouterr().out.strip()

    ledger = files["disclosure-ledger"]
    assert not submit("Read", {"file_path": str(ledger)})
    config_path.write_text("{", encoding="utf-8")
    result = json.loads(submit("Write", _file_call("Write", str(ledger))))
    assert "approve" in result["hookSpecificOutput"]["permissionDecisionReason"].lower()
    assert not submit("Write", _file_call("Write", str(tmp_path / "ordinary.txt")))


@pytest.mark.parametrize("tool", ["Write", "Edit", "NotebookEdit", "apply_patch"])
def test_builtin_policy_files_are_protected_with_an_empty_config(policy_files, tmp_path, tool):
    files = (paths.home() / "agent-cli", tmp_path / "home" / ".synthesis" / "chief-of-staff" / "holds" / "events.jsonl")
    for path in files:
        reason = guards.check(tool, _file_call(tool, str(path)), {}, cwd=str(tmp_path))
        assert reason and "approve" in reason.lower()


@pytest.mark.parametrize("quote", ["", "'", '"'])
def test_the_policy_can_name_its_ledger_with_a_quoted_or_plain_path(policy_files, quote):
    config, files = policy_files
    ledger = files["disclosure-ledger"]
    files["commit-policy"].write_text(f"config_version: 2\ndisclosure_ledger: {quote}{ledger}{quote}\n", encoding="utf-8")
    assert paths.trusted_files(config)[str(ledger)] == "disclosure-ledger"
