"""Regressions for the Slack sync preflight.

Derived from a real failure: a config carries two valid-looking ids per DM
entry (the user id and the conversation id) while the sibling classes use
the field that is wrong for DMs, so a uniform read of ``id`` hands user ids
to a conversation-read call. On 2026-09-01 a careful reader with the config
open, warned about the trap minutes earlier, still derived every DM target
that way. Resolution belongs in one place that fails closed and prints a
census, so a wrong derivation shows as a wrong shape rather than quiet
empties.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "preflight.py"
SPEC = importlib.util.spec_from_file_location("preflight", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)

SKILLS_ROOT = Path(__file__).resolve().parents[2]
WATERMARK = SKILLS_ROOT / "synthesis-daily-rituals" / "scripts" / "sync_watermark.py"

CONFIG = """
workspace: example-workspace
principal_user_id: U0EXAMPLE00
channels:
  - id: C0EXAMPLE01
    name: team-general
    type: public_channel
  - id: C0EXAMPLE02
    name: eng-pull-requests
    type: private_channel
dm_channels:
  - id: U0EXAMPLE01
    name: Jane Doe
    dm_id: D0EXAMPLE01
  - id: U0EXAMPLE02
    name: Sam Lee
    dm_id: D0EXAMPLE02
group_dm_channels:
  - id: C0EXAMPLE03
    name: "Project Alpha team"
"""


def write_config(tmp_path: Path, text: str = CONFIG) -> Path:
    path = tmp_path / "slack-sync.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def run_cli(*argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), *argv], capture_output=True, text=True)


# --- the one read id per class ------------------------------------------------------------


def test_e03_dms_resolve_to_the_conversation_id_never_the_user_id(tmp_path: Path) -> None:
    targets = MODULE.resolve_targets(MODULE._load_config(write_config(tmp_path)))

    dms = [t for t in targets if t.kind == "dm"]
    assert [t.read_id for t in dms] == ["D0EXAMPLE01", "D0EXAMPLE02"]
    assert not any(t.read_id.startswith("U") for t in targets if t.resolved)


def test_declared_set_is_the_shape_the_watermark_gate_takes(tmp_path: Path) -> None:
    targets = MODULE.resolve_targets(MODULE._load_config(write_config(tmp_path)))

    declared = MODULE.declared_set(targets)

    assert declared == {"slack": ["C0EXAMPLE01", "C0EXAMPLE02", "D0EXAMPLE01", "D0EXAMPLE02", "C0EXAMPLE03"]}
    spec = importlib.util.spec_from_file_location("sync_watermark", WATERMARK)
    watermark = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(watermark)
    out = tmp_path / "declared.json"
    out.write_text(json.dumps(declared), encoding="utf-8")
    assert watermark.parse_targets([], str(out)) == declared


def test_census_shows_the_shape(tmp_path: Path) -> None:
    targets = MODULE.resolve_targets(MODULE._load_config(write_config(tmp_path)))

    assert MODULE.census(targets) == "census: 3 C / 2 D / 0 unresolved"


# --- unresolved is reported, never guessed and never silently skipped --------------------------


def test_e03_a_dm_without_dm_id_is_unresolved_by_name_with_the_reason(tmp_path: Path) -> None:
    config = CONFIG.replace("    dm_id: D0EXAMPLE02\n", "")
    targets = MODULE.resolve_targets(MODULE._load_config(write_config(tmp_path, config)))

    sam = next(t for t in targets if t.name == "Sam Lee")
    assert sam.resolved is False
    assert "no dm_id" in sam.reason
    assert MODULE.census(targets) == "census: 3 C / 1 D / 1 unresolved"


def test_e03_a_user_id_offered_as_a_conversation_id_is_refused(tmp_path: Path) -> None:
    """The exact wrong derivation: the user id in the field the reader takes."""
    config = CONFIG.replace("dm_id: D0EXAMPLE01", "dm_id: U0EXAMPLE01")
    targets = MODULE.resolve_targets(MODULE._load_config(write_config(tmp_path, config)))

    jane = next(t for t in targets if t.name == "Jane Doe")
    assert jane.resolved is False
    assert "user id" in jane.reason
    assert "U0EXAMPLE01" not in MODULE.declared_set(targets)["slack"]


def test_a_channel_with_a_dm_prefix_is_unresolved(tmp_path: Path) -> None:
    config = CONFIG.replace("id: C0EXAMPLE02", "id: D0EXAMPLE99")
    targets = MODULE.resolve_targets(MODULE._load_config(write_config(tmp_path, config)))

    channel = next(t for t in targets if t.name == "eng-pull-requests")
    assert channel.resolved is False
    assert "expected C or G" in channel.reason


def test_inactive_entries_are_scoped_out(tmp_path: Path) -> None:
    config = CONFIG.replace("    dm_id: D0EXAMPLE02\n", "    dm_id: D0EXAMPLE02\n    active: false\n")
    targets = MODULE.resolve_targets(MODULE._load_config(write_config(tmp_path, config)))

    assert [t.name for t in targets if t.kind == "dm"] == ["Jane Doe"]


def test_sweep_includes_discovered_dms_once_and_keeps_inactive_ids_out(tmp_path: Path) -> None:
    config = write_config(tmp_path, CONFIG.replace(
        "principal_user_id:", "slack_workspace_domain: fixture.slack.com\nprincipal_user_id:"
    ).replace("    dm_id: D0EXAMPLE02\n", "    dm_id: D0EXAMPLE02\n    active: false\n"))
    before = config.read_bytes()
    def link(conversation: str, number: int) -> str:
        return f"https://fixture.slack.com/archives/{conversation}/p170000010000000{number}"
    args = ["--dm-link", link("D0EXAMPLE01", 0), "--dm-link", link("D0EXAMPLE02", 0)]
    for index in range(6):
        args.extend(["--dm-link", link("D0FOUND01", index) + "?thread_ts=1699400000.000000"])
    args.extend(["--dm-link", link("D0THANKS02", 0), "--group-dm-link", link("G0GROUP03", 0)])
    result = run_cli("--config", str(config), "--json", *args)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["slack"] == [
        "C0EXAMPLE01", "C0EXAMPLE02", "D0EXAMPLE01", "C0EXAMPLE03", "D0FOUND01", "D0THANKS02", "G0GROUP03"
    ]
    assert config.read_bytes() == before


@pytest.mark.parametrize(("flag", "url"), [
    ("--dm-link", "https://other.slack.com/archives/D0FOUND01/p1700000100000000"),
    ("--dm-link", "https://fixture.slack.com/archives/U0MEMBER01/p1700000100000000"),
    ("--dm-link", "https://fixture.slack.com/archives/C0CHANNEL01/p1700000100000000"),
    ("--group-dm-link", "https://fixture.slack.com/archives/D0FOUND01/p1700000100000000"),
    ("--dm-link", "https://fixture.slack.com/archives/D0FOUND01"),
])
def test_discovery_refuses_an_unverified_link_without_overwriting_targets(tmp_path: Path, flag: str, url: str) -> None:
    config = write_config(tmp_path, CONFIG + "\nslack_workspace_domain: fixture.slack.com\n")
    out = tmp_path / "targets.json"
    out.write_text("previous")
    result = run_cli("--config", str(config), "--out", str(out), flag, url)
    assert result.returncode == 2 and "permalink" in result.stderr
    assert out.read_text() == "previous"


def test_discovery_requires_the_workspace_domain(tmp_path: Path) -> None:
    result = run_cli("--config", str(write_config(tmp_path)), "--dm-link",
                     "https://fixture.slack.com/archives/D0FOUND01/p1700000100000000")
    assert result.returncode == 2 and "slack_workspace_domain" in result.stderr


ENTERPRISE = ("\nslack_workspace_domain: fixture.slack.com\nslack_workspace_id: T0HOME01\n"
              "slack_enterprise_domain: example.enterprise.slack.com\n")


def test_enterprise_links_match_workspace_and_conversation(tmp_path):
    config = write_config(tmp_path, CONFIG.replace(
        "    dm_id: D0EXAMPLE02", "    dm_id: D0EXAMPLE02\n    active: false"
    ) + ENTERPRISE)
    before = config.read_bytes()
    context = tmp_path / "conversations.json"
    ids = ["D0FOUND01", "D0THANKS02", "G0FOUND03", "D0EXAMPLE02"]
    context.write_text(json.dumps([{"id": i, "context_team_id": "T0HOME01",
                                    "is_im": i.startswith("D"), "is_mpim": i.startswith("G")} for i in ids]))
    args = ["--config", str(config), "--conversation-context", str(context), "--json"]
    for i in ids + ids[:1]:
        args.extend(["--dm-link" if i.startswith("D") else "--group-dm-link",
                     f"https://example.enterprise.slack.com/archives/{i}/p1700000100000000?thread_ts=1699400000.000000"])
    result = run_cli(*args)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["slack"] == [
        "C0EXAMPLE01", "C0EXAMPLE02", "D0EXAMPLE01", "C0EXAMPLE03", *ids[:3]
    ]
    assert config.read_bytes() == before


@pytest.mark.parametrize("case", [
    "unconfigured", "different enterprise", "lookalike", "missing workspace", "wrong workspace",
    "wrong conversation", "wrong kind", "duplicate", "empty", "no context", "malformed", "wrong field",
])
def test_shared_host_never_authorizes_discovery_alone(tmp_path, case):
    setup = ENTERPRISE
    if case == "unconfigured":
        setup = setup.split("slack_enterprise_domain")[0]
    if case == "missing workspace":
        setup = setup.replace("slack_workspace_id: T0HOME01", "")
    host = {"different enterprise": "else.enterprise.slack.com",
            "lookalike": "example.enterprise.slack.com.example.org"}.get(case, "example.enterprise.slack.com")
    args = ["--config", str(write_config(tmp_path, CONFIG + setup)), "--dm-link",
            f"https://{host}/archives/D0FOUND01/p1700000100000000", "--json"]
    row = {"id": "D0FOUND01", "context_team_id": "T0HOME01", "is_im": True}
    row.update({"wrong workspace": {"context_team_id": "T0OTHER01"},
                "wrong conversation": {"id": "D0OTHER01"},
                "wrong kind": {"is_im": False}, "wrong field": {"is_im": "true"}}.get(case, {}))
    if case != "no context":
        context = tmp_path / "conversations.json"
        rows = {"duplicate": [row, row], "empty": []}.get(case, [row])
        context.write_text("[" if case == "malformed" else json.dumps(rows))
        args.extend(["--conversation-context", str(context)])
    result = run_cli(*args)
    assert result.returncode == 2 and not result.stdout and "Traceback" not in result.stderr


@pytest.mark.parametrize("case", [
    "direct", "group", "unapproved", "wrong organization", "other team", "two teams",
    "more pages", "missing cursor", "failed", "malformed", "no workspace list",
    "wrong type", "not shared", "external", "unconfirmed", "wrong enterprise field",
    "wrong link", "other conversation", "inactive", "wrong target after good one",
    "wrong team context", "contradictory team", "missing team", "explicit more", "org used as team",
])
def test_org_scoped_messages_require_explicit_routing_and_one_workspace(tmp_path, case):
    config = CONFIG + ENTERPRISE
    if case != "unapproved":
        config += "slack_shared_dm_enterprise_id: E0ORG01\n"
    if case == "missing team":
        config = config.replace("slack_workspace_id: T0HOME01", "")
    group = case == "group"
    cid = "G0GROUP01" if group else "D0FOUND01"
    if case == "inactive":
        config = config.replace("    dm_id: D0EXAMPLE02", f"    dm_id: {cid}\n    active: false")
    row = {"id": cid, "context_team_id": "E0ORG01", "is_org_shared": True, "is_shared": True,
           "is_mpim" if group else "is_im": True}
    row.update({"wrong organization": {"context_team_id": "E0ELSE01"},
                "wrong team context": {"context_team_id": "T0OTHER01"},
                "contradictory team": {"context_team_id": "T0HOME01"},
                "wrong enterprise field": {"enterprise_id": "E0ELSE01"},
                "other conversation": {"id": "D0OTHER01"}, "wrong type": {"is_mpim": True},
                "not shared": {"is_shared": False}, "external": {"is_ext_shared": True},
                "unconfirmed": {"is_org_shared": "true"}}.get(case, {}))
    ctx = tmp_path / "conversations.json"
    ctx.write_text(json.dumps([row]))
    host = "wrong" if case == "wrong link" else "example"
    url = f"https://{host}.enterprise.slack.com/archives/{cid}/p1700000100000000"
    out = tmp_path / "targets.json"
    args = ["--config", str(write_config(tmp_path, config)), "--conversation-context", str(ctx),
            "--group-dm-link" if group else "--dm-link", url, "--out", str(out), "--json"]
    if case == "wrong target after good one":
        args.extend(["--dm-link", url.replace(cid, "D0OTHER01")])
    if case != "no workspace list":
        workspace = tmp_path / "workspace.json"
        teams = [{"id": "T0OTHER01" if case in {"other team", "contradictory team"} else "T0HOME01"}]
        if case == "org used as team":
            teams = [{"id": "E0ORG01"}]
        if case == "two teams":
            teams.append({"id": "T0OTHER01"})
        page = {} if case == "missing cursor" else {"next_cursor": "more" if case == "more pages" else ""}
        reply = {"ok": case != "failed", "teams": teams, "response_metadata": page}
        if case == "explicit more":
            reply["has_more"] = True
        workspace.write_text("[" if case == "malformed" else json.dumps(reply))
        args.extend(["--workspace-context", str(workspace)])
    result = run_cli(*args)
    if case in {"direct", "group", "inactive"}:
        assert result.returncode == 0, result.stderr
        assert json.loads(out.read_text())["slack"].count(cid) == int(case != "inactive")
    else:
        assert result.returncode == 2 and not result.stdout and "Traceback" not in result.stderr
        assert not out.exists()


def test_unidentified_inactive_dm_holds_new_targets(tmp_path: Path) -> None:
    config = write_config(tmp_path, CONFIG.replace("    dm_id: D0EXAMPLE02", "    active: false")
                          + "\nslack_workspace_domain: fixture.slack.com\n")
    result = run_cli("--config", str(config), "--dm-link",
                     "https://fixture.slack.com/archives/D0FOUND01/p1700000100000000")
    assert result.returncode == 2 and "inactive" in result.stderr


# --- the CLI fails closed ------------------------------------------------------------------------


def test_cli_prints_table_and_census_and_writes_the_declared_set(tmp_path: Path) -> None:
    out = tmp_path / "declared.json"

    done = run_cli("--config", str(write_config(tmp_path)), "--out", str(out))

    assert done.returncode == 0, done.stderr
    assert "| dm | D0EXAMPLE01 | Jane Doe | resolved |" in done.stdout
    assert "census: 3 C / 2 D / 0 unresolved" in done.stdout
    assert json.loads(out.read_text(encoding="utf-8")) == {
        "slack": ["C0EXAMPLE01", "C0EXAMPLE02", "D0EXAMPLE01", "D0EXAMPLE02", "C0EXAMPLE03"]
    }


def test_cli_exits_one_when_a_declared_target_is_unresolved(tmp_path: Path) -> None:
    config = CONFIG.replace("    dm_id: D0EXAMPLE02\n", "")

    done = run_cli("--config", str(write_config(tmp_path, config)), "--json")

    assert done.returncode == 1
    assert json.loads(done.stdout) == {"slack": ["C0EXAMPLE01", "C0EXAMPLE02", "D0EXAMPLE01", "C0EXAMPLE03"]}
    assert "unresolved" in done.stderr


def test_cli_refuses_an_empty_resolved_set(tmp_path: Path) -> None:
    done = run_cli("--config", str(write_config(tmp_path, "workspace: w\nchannels: []\n")))

    assert done.returncode == 2
    assert "refused" in done.stderr


def test_cli_refuses_a_malformed_config(tmp_path: Path) -> None:
    done = run_cli("--config", str(write_config(tmp_path, "channels:\n  - just-a-string\n")))

    assert done.returncode == 2
    assert "must be a mapping" in done.stderr

    missing = run_cli("--config", str(tmp_path / "absent.yaml"))
    assert missing.returncode == 2


# --- the principal's own messages are searched by user id (A21) ---------------------------------
# On 2026-11-19 a connector's `from:me` returned another person's message as the newest of the principal's own, and an
# explicit `from:<@ID>` returned the right one: `me` names whatever account the connector searches as.


def test_the_table_names_the_principal_for_the_own_message_search(tmp_path: Path) -> None:
    done = run_cli("--config", str(write_config(tmp_path)))
    assert done.returncode == 0, done.stderr
    assert "from:<@U0EXAMPLE00>" in done.stdout and "from:me" not in done.stdout


def test_a_config_that_names_no_principal_exits_one_and_keeps_the_declared_set(tmp_path: Path) -> None:
    done = run_cli("--config", str(write_config(tmp_path, CONFIG.replace("principal_user_id: U0EXAMPLE00\n", ""))), "--json")
    assert done.returncode == 1
    assert "principal_user_id" in done.stderr and "from:me" in done.stderr
    assert json.loads(done.stdout) == {"slack": ["C0EXAMPLE01", "C0EXAMPLE02", "D0EXAMPLE01", "D0EXAMPLE02", "C0EXAMPLE03"]}


@pytest.mark.parametrize("value", ["me", "D0EXAMPLE01", "C0EXAMPLE01", "<@U0EXAMPLE00>", "u0example00", "U", "'U0 EX'"])
def test_a_principal_that_is_no_user_id_is_refused(tmp_path: Path, value: str) -> None:
    done = run_cli("--config", str(write_config(tmp_path, CONFIG.replace("U0EXAMPLE00", value))))
    assert done.returncode == 2 and "principal_user_id" in done.stderr


def test_an_enterprise_grid_user_id_is_a_principal(tmp_path: Path) -> None:
    done = run_cli("--config", str(write_config(tmp_path, CONFIG.replace("U0EXAMPLE00", "W0EXAMPLE00"))))
    assert done.returncode == 0 and "from:<@W0EXAMPLE00>" in done.stdout


# --- the documented rules the mechanism depends on ----------------------------------------------


def test_slack_sync_names_the_preflight_command_and_census() -> None:
    text = (SKILLS_ROOT / "synthesis-slack-sync" / "SKILL.md").read_text(encoding="utf-8")
    text += (SKILLS_ROOT / "synthesis-slack-sync" / "references" / "sync-protocol.md").read_text(encoding="utf-8")
    assert "scripts/preflight.py --config" in text
    assert "census" in text
    assert "produced by hand" not in text
    assert "principal_user_id" in text and "from:<@" in text


def test_rituals_take_the_declared_set_from_preflight() -> None:
    """The consumer side of --out: the daily rituals' watermark status reads this run's file."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in (SKILLS_ROOT / "synthesis-daily-rituals").rglob("*.md"))
    assert "preflight.py" in text
    assert "never a stored copy" in text


# --- the config is read with the standard library only (R8.5) -----------------------------------


def test_the_documented_config_shape_reads(tmp_path: Path) -> None:
    text = (SKILLS_ROOT / "synthesis-slack-sync" / "references" / "configuration.md").read_text(encoding="utf-8")
    example = text.split("```yaml\n", 1)[1].split("```", 1)[0]
    data = MODULE._load_config(write_config(tmp_path, example))
    assert data["workspace"] == "example-workspace"
    assert data["dm_channels"] == [] and data["group_dm_channels"] == []
    assert [c["id"] for c in data["channels"]] == ["C0EXAMPLE01", "C0EXAMPLE02"]
    assert data["principal_user_id"] == "U0EXAMPLE00"


# Quotes, escapes, comments and booleans: the shared reader's cases in tests/test_yamlish.py.


@pytest.mark.parametrize("text", ["channels:\n  - {id: &c C1}\n", "  indented: first\n", "channels:\n\t- id: C1\n",
                                  "no colon here\n"])
def test_a_config_that_cannot_be_read_or_declares_nothing_is_refused(tmp_path: Path, text: str) -> None:
    done = run_cli("--config", str(write_config(tmp_path, text)))
    assert done.returncode == 2 and "error" in done.stderr


def test_a_json_config_is_read_as_json(tmp_path: Path) -> None:
    path = tmp_path / "slack-sync.json"
    path.write_text(json.dumps({"workspace": "w", "principal_user_id": "U0JSON00", "channels": [{"id": "C0JSON", "name": "j"}]}),
                    encoding="utf-8")
    done = run_cli("--config", str(path), "--json")
    assert done.returncode == 0 and json.loads(done.stdout) == {"slack": ["C0JSON"]}


def test_preflight_runs_under_apple_python(tmp_path: Path) -> None:
    if not Path("/usr/bin/python3").exists():
        pytest.skip("/usr/bin/python3 is not on this host")
    done = subprocess.run(["/usr/bin/python3", str(SCRIPT), "--config", str(write_config(tmp_path))],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "census: 3 C / 2 D / 0 unresolved" in done.stdout
