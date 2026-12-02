# SPDX-License-Identifier: Apache-2.0
"""Each test's own harness folders: the Claude Code, Codex and Muse transcripts it writes, never this Mac's."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def own_harness_folders(tmp_path, monkeypatch):
    for key, folder in (("CLAUDE_CONFIG_DIR", "claude"), ("CODEX_HOME", "codex"), ("XDG_DATA_HOME", "xdg")):
        monkeypatch.setenv(key, str(tmp_path / "harness" / folder))
    for key in ("SYNTHESIS_SESSION", "CLAUDE_CODE_SESSION_ID", "CLAUDECODE", "CODEX_THREAD_ID", "MUSE_SESSION_ID"):
        monkeypatch.delenv(key, raising=False)
