"""setup in OpenCode and Antigravity (folders.py): what it writes, what stays the person's, and that uninstall takes out its own."""

import json
import os
import plistlib
import subprocess
import sys

import folders
import pytest
import setup
from synthesis import antigravity, doctor, opencode, paths

OPENCODE = f"""#!{sys.executable} -IS
import json, os, sys
said, file = sys.argv[1:], os.path.join(os.environ["HOME"], ".config", "opencode", "service.json")
with open(os.path.join(os.environ["HOME"], "calls"), "a") as log:
    log.write(" ".join(said[:5]) + "\\n")
held = json.load(open(file)) if os.path.exists(file) else {{}}
if said == ["--version"]:
    print(os.environ.get("FAKE_VERSION", "2.7.0"))
elif said[:2] == ["service", "status"]:
    print("http://127.0.0.1:1")
elif said[:3] == ["service", "get", "env"]:
    print(held.get("env", {{}}).get(said[3], ""))
elif said[0] == "service":
    held.setdefault("env", {{}})[said[3]] = said[4] if said[1] == "set" else ""
    os.makedirs(os.path.dirname(file), exist_ok=True)
    json.dump(held, open(file, "w"))
elif said[0] != "reload":
    sys.exit(3)
"""


CORE, WRITING, CODE = (f"skills/synthesis-{name}/SKILL.md" for name in ("checkpoint", "writing-craft", "code-planning"))


@pytest.fixture
def source(tmp_path):
    """A release's files: three skills of three collections, the collections file, and the packages of both apps."""
    repo = tmp_path / "source"
    real = {name: (setup.REPO / name).read_text("utf-8") for name in (CORE, WRITING, CODE, "skills/synthesis-skills-manager/assets/collections.json")}
    for name, text in {**real, ".muse-plugin/plugin.json": json.dumps({"capabilities": {"skills": [{"path": name} for name in (CORE, WRITING, CODE)]}}),
                       ".opencode-plugin/package.json": '{"version": "5.87.0"}', ".antigravity-plugin/plugin.json": '{"version": "5.87.0"}'}.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    for line in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"]):
        subprocess.run(["git", "-C", str(repo), *line], check=True)
    return repo


@pytest.fixture
def binary(tmp_path, monkeypatch):
    file = tmp_path / "opencode"
    file.write_text(OPENCODE)
    file.chmod(0o755)
    monkeypatch.setenv("SYNTHESIS_OPENCODE_BIN", str(file))
    return str(file)


@pytest.fixture
def agy(tmp_path, monkeypatch):
    """Antigravity's command, and no Antigravity app on this Mac."""
    file = tmp_path / "agy"
    file.write_text(f"#!{sys.executable} -IS\nimport os, sys\nassert sys.argv[1:] == ['--version']\nprint(os.environ.get('FAKE_AGY', '1.6.7'))\n")
    file.chmod(0o755)
    monkeypatch.setenv("SYNTHESIS_AGY_BIN", str(file))
    monkeypatch.setattr(antigravity, "APP", str(tmp_path / "Antigravity.app"))
    return str(file)


def _calls(isolated):
    return (isolated / "calls").read_text().splitlines()


def test_opencode_gets_both_plugins_and_keeps_them_until_uninstall(isolated, source, binary):
    config, copy = isolated / ".config" / "opencode", paths.plugin_copy()
    assert setup.install_plugin("opencode", binary, source=source, dry_run=True).startswith("opencode: would write") and not copy.exists()
    said = setup.install_plugin("opencode", binary, source=source)
    assert said.startswith("opencode: installed synthesis-skills 5.87.0") and "stopped" in said
    assert [link.name for link in sorted((config / "plugins").iterdir())] == ["synthesis-guard", "synthesis-skills"]
    assert (config / "plugins" / "synthesis-skills" / "package.json").is_file() and (copy / CORE).is_file()
    assert [p["resource"] for p in json.loads((config / "opencode.json").read_text())["policies"]] == [str(link) for link in opencode.links()]
    assert setup.plugin_entry("opencode", binary) == {"version": "5.87.0", "path": copy, "enabled": True, "problem": ""}
    before = len(_calls(isolated))
    assert setup.install_plugin("opencode", binary, source=source) == "opencode: updated synthesis-skills 5.87.0"
    assert _calls(isolated)[before:] == ["--version", "service get env OPENCODE_CONFIG_CONTENT", "service status", "reload"]
    assert folders.take("opencode", binary) == ["opencode: removed synthesis-skills"]
    assert not list((config / "plugins").iterdir()) and not (config / "opencode.json").exists() and not copy.exists()
    assert json.loads((config / "service.json").read_text())["env"] == {opencode.LATE: ""} and opencode.installed() is None


def test_what_a_person_has_in_opencode_stays_byte_for_byte(isolated, source, binary):
    config, own = isolated / ".config" / "opencode", '{\n  // mine\n  "policies": [\n    {"action": "tool.use", "resource": "x", "effect": "deny"}, // why\n  ],\n}\n'
    config.mkdir(parents=True)
    (config / "opencode.json").write_text(own)
    (config / "service.json").write_text(json.dumps({"password": "p", "env": {opencode.LATE: '{"plugins": ["/mine"]}'}}))
    setup.install_plugin("opencode", binary, source=source)
    late = json.loads(json.loads((config / "service.json").read_text())["env"][opencode.LATE])
    assert late == {"plugins": ["/mine", *map(str, opencode.links())]} and "// mine" in (config / "opencode.json").read_text()
    folders.take("opencode", binary)
    assert (config / "opencode.json").read_text() == own
    assert json.loads((config / "service.json").read_text()) == {"password": "p", "env": {opencode.LATE: '{"plugins": ["/mine"]}'}}


@pytest.mark.skipif(not os.environ.get("SYNTHESIS_TEST_OPENCODE"), reason="SYNTHESIS_TEST_OPENCODE names no OpenCode to ask")
def test_the_real_opencode_keeps_what_setup_writes_and_gives_it_back(isolated, source):
    real, service = os.environ["SYNTHESIS_TEST_OPENCODE"], isolated / ".config" / "opencode" / "service.json"
    assert setup.install_plugin("opencode", real, source=source).startswith("opencode: installed")
    assert json.loads(json.loads(service.read_text())["env"][opencode.LATE]) == {"plugins": [str(link) for link in opencode.links()]}
    assert setup.install_plugin("opencode", real, source=source) == "opencode: updated synthesis-skills 5.87.0"
    assert folders.take("opencode", real) == ["opencode: removed synthesis-skills"]
    assert opencode.installed() is None and opencode.LATE not in service.read_text()


def test_opencode_is_refused_before_anything_changes(isolated, source, binary, monkeypatch):
    config = isolated / ".config" / "opencode"
    (config / "plugins" / "synthesis-guard").mkdir(parents=True)
    with pytest.raises(setup.SetupError, match="did not make"):
        setup.install_plugin("opencode", binary, source=source)
    (config / "plugins" / "synthesis-guard").rmdir()
    (config / "opencode.json").write_text("[]")
    with pytest.raises(setup.SetupError, match="no JSON object"):
        setup.install_plugin("opencode", binary, source=source)
    monkeypatch.setenv("FAKE_VERSION", "2.6.9")
    with pytest.raises(setup.SetupError, match="2.6.9 is older than 2.7.0: update OpenCode"):
        setup.install_plugin("opencode", binary, source=source)
    assert (config / "opencode.json").read_text() == "[]" and opencode.installed() is None
    assert not any(line.startswith("service set") for line in _calls(isolated))


def test_an_install_keeps_the_collections_a_person_chose_and_a_whole_set_stays_whole(source, binary):
    def held():
        return [(paths.plugin_copy() / name).is_file() for name in (CORE, WRITING, CODE)]
    setup.install_plugin("opencode", binary, source=source, chosen=["writing"])
    assert held() == [True, True, False]
    paths.write_json(setup.collections_record(), {"collections": ["writing"]})
    setup.install_plugin("opencode", binary, source=source)  # as a release does, which names none
    assert held() == [True, True, False]
    folders.take("opencode", binary)
    setup.install_plugin("opencode", binary, source=source)
    assert "--collections added nothing here" in setup.install_plugin("opencode", binary, source=source, chosen=["writing"])
    assert held() == [True, True, True]


def test_the_doctor_says_what_is_no_longer_as_setup_left_it(isolated, source, binary):
    setup.install_plugin("opencode", binary, source=source)
    assert doctor.check_plugin("opencode", opencode.installed()).status == "ok"
    (isolated / ".config" / "opencode" / "opencode.json").unlink()
    guard = next(iter(opencode.links()))
    guard.unlink()
    line = doctor.check_plugin("opencode", opencode.installed())
    assert line.status == "fail" and "opencode.json does not keep it on" in line.detail and "synthesis-guard does not lead to" in line.detail


def test_antigravity_gets_the_skills_and_the_hooks_and_a_persons_own_stay_byte_for_byte(isolated, source, agy):
    config, copy = isolated / ".gemini" / "config", paths.plugin_copy()
    own = {"hooks.json": '{\n  "mine": {\n    "Stop": []\n  }\n}\n', "plugins.json": '{"entries": [{"path": "~/mine"}]}\n'}
    config.mkdir(parents=True)
    for name, text in own.items():
        (config / name).write_text(text)
    assert setup.install_plugin("antigravity", agy, source=source) == "antigravity: installed synthesis-skills 5.87.0"
    hooks = json.loads((config / "hooks.json").read_text())
    (name,) = set(hooks) - set(json.loads(own["hooks.json"]))
    assert name.startswith("synthesis-") and hooks == {**json.loads(own["hooks.json"]), name: antigravity.hooks_entry()}
    assert json.loads((config / "plugins.json").read_text())["entries"] == [{"path": "~/mine"}, {"path": str(copy.parent)}]
    assert setup.plugin_entry("antigravity", agy) == {"version": "5.87.0", "path": copy, "enabled": True, "problem": ""} and (copy / CORE).is_file()
    assert setup.install_plugin("antigravity", agy, source=source) == "antigravity: updated synthesis-skills 5.87.0"
    assert folders.take("antigravity", agy) == ["antigravity: removed synthesis-skills"]
    assert {name: (config / name).read_text() for name in own} == own and antigravity.installed() is None and not copy.exists()


def test_one_copy_serves_both_apps_and_goes_with_the_last(isolated, source, binary, agy):
    for client, program in (("opencode", binary), ("antigravity", agy)):
        setup.install_plugin(client, program, source=source)
    folders.take("opencode", binary)
    assert (paths.plugin_copy() / CORE).is_file() and not antigravity.installed()["problem"]
    folders.take("antigravity", agy)
    assert not paths.plugin_copy().exists() and not list((isolated / ".gemini" / "config").iterdir())


def test_an_antigravity_too_old_for_the_guard_is_refused_and_an_old_command_beside_a_new_app_is_named(source, agy, monkeypatch):
    monkeypatch.setenv("FAKE_AGY", "1.2.7")
    with pytest.raises(setup.SetupError, match="agy 1.2.7 is older than 1.6.1: update Antigravity"):
        setup.install_plugin("antigravity", agy, source=source)
    assert antigravity.installed() is None
    (setup.Path(antigravity.APP) / "Contents").mkdir(parents=True)
    (setup.Path(antigravity.APP) / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": "2.43.1"}))
    assert "agy 1.2.7 is older than 1.6.1, so update it: until then the guard may refuse every call there" in setup.install_plugin("antigravity", agy, source=source)


def test_a_file_antigravity_itself_could_not_read_is_left_as_it_is(isolated, source, agy):
    file = isolated / ".gemini" / "config" / "hooks.json"
    file.parent.mkdir(parents=True)
    file.write_text('{\n  // mine\n}\n')  # Antigravity takes no comment, and passes such a file over whole
    with pytest.raises(setup.SetupError, match="hooks.json was left as it is, and nothing was installed: the file holds no JSON object"):
        setup.install_plugin("antigravity", agy, source=source)
    assert file.read_text() == '{\n  // mine\n}\n' and not (file.parent / "plugins.json").exists()
