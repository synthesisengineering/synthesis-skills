"""release.py --dsh (C9, step 4): a release installs synthesis's adapter into DeepSeek Harness only when asked.

With --dsh the release runs setup's dsh install from its verified clone, after the three harnesses and the runtime: the
adapter bundle built from the clone, installed with dsh's own command and its bytes read back, and the principal's code
asked for, as every dsh install asks. Without the option nothing touches dsh. A dsh install that waits or fails leaves
the release incomplete, and says why.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "skills" / "synthesis-onboarding" / "scripts", Path(__file__).resolve().parents[1] / "scripts"):
    sys.path.insert(0, str(path))

import release  # noqa: E402
import setup  # noqa: E402
from synthesis import guards  # noqa: E402


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "home" / ".synthesis" / "v5"))
    for key in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MUSE_SESSION_ID", "SYNTHESIS_SESSION", "DSH_SESSION_ID"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def staged(tmp_path, monkeypatch):
    """Every stage before dsh's stood in for, as the release's other tests stand them in: the clone is v5.1.0."""
    clone = tmp_path / "clone"
    clone.mkdir()
    monkeypatch.setattr(release, "preflight", lambda repo, **k: ("5.1.0", "a" * 40, []))
    monkeypatch.setattr(release, "fresh_clone", lambda sha, **k: clone)
    monkeypatch.setattr(release, "manifest_version", lambda repo: ("5.1.0", "the manifests agree"))
    monkeypatch.setattr(release, "runtime_listing", lambda clone, sha: {})
    monkeypatch.setattr(release, "hold_train", lambda repo, session, version: "train")
    monkeypatch.setattr(release.board, "release", lambda session, paths: None)
    monkeypatch.setattr(release, "publish", lambda repo, version, dry_run: ["pushed"])
    monkeypatch.setattr(release, "github_release", lambda repo, version, dry_run: ["github"])
    monkeypatch.setattr(release, "homebrew_formula", lambda repo, version, dry_run: (["tap: nothing to move"], None))
    monkeypatch.setattr(release, "install_and_verify", lambda *a: (["installed"], {"claude": tmp_path}, ["claude"]))
    monkeypatch.setattr(release, "clone_problems", lambda *a: [])
    monkeypatch.setattr(release.install, "install", lambda source, **k: "runtime")
    monkeypatch.setattr(release, "installed_doctor", lambda home: (True, ["synthesis doctor: healthy"]))
    asked = []

    def install_dsh(source, dry_run=False, session=None):
        asked.append((source, dry_run, session))
        return [f"dsh: {'would install' if dry_run else 'installed'} synthesis-skills-dsh 5.1.0 into the desktop profile"]
    monkeypatch.setattr(release.setup, "install_dsh", install_dsh)
    return clone, asked


def test_without_the_option_a_release_leaves_dsh_alone(tmp_path, staged, capsys):
    clone, asked = staged
    assert release.main(["--repo-root", str(tmp_path), "--session", "s1"]) == 0
    assert asked == [] and "dsh" not in capsys.readouterr().out


def test_with_the_option_the_release_installs_the_adapter_from_its_clone(tmp_path, staged, capsys):
    clone, asked = staged
    assert release.main(["--repo-root", str(tmp_path), "--session", "s1", "--dsh"]) == 0
    assert asked == [(clone, False, {"session_id": "s1"})]
    out = capsys.readouterr().out
    assert "dsh: installed synthesis-skills-dsh 5.1.0" in out and "release complete: v5.1.0" in out
    assert out.index("runtime") < out.index("dsh: installed")  # after the runtime it runs


def test_a_dsh_install_that_waits_or_fails_leaves_the_release_incomplete(tmp_path, staged, monkeypatch, capsys):
    def waits(source, dry_run=False, session=None):
        raise setup.SetupError("dsh: this installs synthesis's adapter into DeepSeek Harness: ask the principal to type "
                               "approve followed by the code 1a2b3c")
    monkeypatch.setattr(release.setup, "install_dsh", waits)
    assert release.main(["--repo-root", str(tmp_path), "--session", "s1", "--dsh"]) == 1
    out = capsys.readouterr().out
    assert "dsh: NOT installed: " in out and "approve followed by the code 1a2b3c" in out and "release NOT complete" in out


def test_a_dry_run_asks_setup_for_its_plan_only(tmp_path, staged, capsys):
    clone, asked = staged
    assert release.main(["--repo-root", str(tmp_path), "--session", "s1", "--dsh", "--dry-run"]) == 0
    assert asked == [(clone, True, {"session_id": "s1"})] and "dsh: would install" in capsys.readouterr().out


def test_the_option_is_documented_and_the_guard_lets_the_launcher_carry_it(capsys):
    with pytest.raises(SystemExit):
        release.main(["--help"])
    assert "--dsh" in capsys.readouterr().out
    assert guards.RELEASE_OPTIONS["--dsh"] is None
    assert ".dsh-plugin/package.json" in release.MANIFESTS


@pytest.mark.parametrize("selection", ["codex,dsh", "codex,unknown", " ", "claude,", " ,muse"])
@pytest.mark.parametrize("action", ["install", "release"])
def test_explicit_client_selection_stops_before_release_preflight(selection, action, tmp_path, monkeypatch, capsys):
    def unexpected_preflight(*args, **kwargs):
        pytest.fail("invalid --clients reached the release preflight")

    monkeypatch.setattr(release, "preflight", unexpected_preflight)
    monkeypatch.setattr(release, "install_preflight", unexpected_preflight)
    args = ["--install-only", "--tag", "v5.1.0"] if action == "install" else ["--repo-root", str(tmp_path)]
    with pytest.raises(SystemExit) as stopped:
        release.main([*args, "--dry-run", "--clients", selection])
    assert stopped.value.code == 2
    error = capsys.readouterr().err
    assert "--clients" in error
    if "dsh" in selection:
        assert "--dsh" in error


@pytest.mark.parametrize("selection,expected", [
    ([], ["claude", "codex", "muse", "opencode", "antigravity"]),
    (["--clients", ""], []),
    (["--clients", "muse, codex,muse"], ["muse", "codex"]),
    (["--clients", "claude"], ["claude"]),
])
def test_explicit_client_selection_uses_each_requested_app_once(selection, expected, staged, tmp_path, monkeypatch):
    planned = []

    def record_plan(repo, version, clients, dry_run, check):
        assert dry_run
        planned.extend(clients)
        return [], {}, []

    monkeypatch.setattr(release, "install_and_verify", record_plan)
    assert release.main(["--repo-root", str(tmp_path), "--session", "s1", "--dry-run", *selection]) == 0
    assert planned == expected
