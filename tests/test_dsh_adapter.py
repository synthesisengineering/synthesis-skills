"""C9, step 2: synthesis's adapter for DeepSeek Harness runs inside dsh's own process and calls the stable hook launcher.

Its tests are JavaScript, run with Node's own runner (.dsh-plugin/tests/adapter.test.mjs) against a stub of dsh's
plugin context and a stub of the launcher: each of the four events runs synthesis's hook, a deny is the call's denial
and the denial of a guard no later listener can undo, and a hook that cannot start, crashes, prints what is no JSON or
answers past its limit holds the call. CI requires Node (SYNTHESIS_REQUIRE_NODE=1), as it requires Chrome for the
browser tests; without it this skips locally.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / ".dsh-plugin"
NODE_FLOOR = (20, 0)  # node:test, stable, with its TAP reporter


def node() -> str:
    """A Node here new enough to run node:test: the one on PATH, else Homebrew's or a /usr/local one."""
    for candidate in (shutil.which("node"), "/opt/homebrew/bin/node", "/usr/local/bin/node"):
        if not candidate or not os.access(candidate, os.X_OK):
            continue
        try:
            said = subprocess.run([candidate, "--version"], capture_output=True, text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            continue
        found = re.fullmatch(r"v(\d+)\.(\d+)\.\d+.*", said)
        if found and (int(found[1]), int(found[2])) >= NODE_FLOOR:
            return candidate
    return ""


def test_the_adapter_passes_its_own_tests(tmp_path):
    found = node()
    if not found:
        if os.environ.get("SYNTHESIS_REQUIRE_NODE") == "1":
            pytest.fail(f"no Node {NODE_FLOOR[0]} or later was found, and SYNTHESIS_REQUIRE_NODE=1 requires one")
        pytest.skip(f"no Node {NODE_FLOOR[0]} or later on this machine; CI requires it")
    env = {key: value for key, value in os.environ.items() if not key.startswith("NODE_")}
    env.update(HOME=str(tmp_path), DSH_HOME=str(tmp_path / "dsh"), TMPDIR=str(tmp_path))
    done = subprocess.run([found, "--test", "--test-reporter=tap", str(PLUGIN / "tests" / "adapter.test.mjs")],
                          capture_output=True, text=True, timeout=300, env=env, cwd=str(PLUGIN))
    assert done.returncode == 0, done.stdout[-8000:] + done.stderr[-4000:]
    ran = re.search(r"(?m)^# pass (\d+)$", done.stdout)
    assert ran and int(ran[1]) >= 27 and re.search(r"(?m)^# fail 0$", done.stdout), done.stdout[-3000:]  # includes both catalog checks


def test_the_adapter_names_no_absolute_path_and_imports_only_node_s_own_modules():
    source = (PLUGIN / "index.js").read_text(encoding="utf-8")
    imported = re.findall(r"""(?m)^import .* from ['"]([^'"]+)['"]""", source)
    assert imported and all(name.startswith("node:") for name in imported), imported
    assert not re.search(r"""['"]/(?:Users|home|opt|Applications)/""", source)


def test_first_request_with_the_offline_vendor_compaction_engine():
    """Exercise the actual AgentLoop, compaction service and tool pipeline in an isolated, pinned package installation."""
    fixture = os.environ.get("SYNTHESIS_TEST_DSH_RUNTIME")
    if not fixture:
        pytest.skip("set SYNTHESIS_TEST_DSH_RUNTIME to a directory of pinned DeepSeek test libraries")
    executable = node()
    assert executable, "the offline DeepSeek test requires Node"
    env = {key: value for key, value in os.environ.items() if not key.startswith("NODE_")}
    env["SYNTHESIS_TEST_DSH_RUNTIME"] = str(Path(fixture).resolve())
    done = subprocess.run([executable, "--test", "--test-reporter=tap", str(PLUGIN / "tests" / "compaction-engine.test.mjs")],
                          capture_output=True, text=True, timeout=60, env=env, cwd=str(PLUGIN))
    assert done.returncode == 0, done.stdout[-6000:] + done.stderr[-2000:]
    assert re.search(r"(?m)^# pass 5$", done.stdout) and re.search(r"(?m)^# skipped 0$", done.stdout)
