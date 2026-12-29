"""A commit in a repository whose own pre-commit hook runs one of the release's scripts, judged as if the hook's lines were
typed. In a file of its own since 5.81.1: with the tests of the runtime's scripts, whose Mac it borrows, it made the
longest group of the test run, which was cut off at its time limit twice on 2026-12-25."""

from __future__ import annotations

import re
import subprocess

import pytest

from test_runtime_skill_scripts import FETCHER, ROOT, _verdict, _work, mac  # noqa: F401

# December 21 to 24, 2026: six chats' commits waited 14 times for the principal's code because the repository's own pre-commit hook
# runs the meeting reader, as this plugin's text tells it to. Since 5.84.0 a hook is judged as any script is: what the guard
# cannot read runs, unless it comes near where approvals are kept.

GATE = ROOT / "skills" / "synthesis-meeting-transcripts" / "references" / "transcript-primary-and-commit-gate.md"
READER = 'python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals/scripts/relied_on.py" --all || exit 1\n'
MEETING = f'python3 -s "$HOME/.synthesis/v5/current/{FETCHER}" --staged-filings || exit 1\n'
STATE = '"$HOME/.synthesis/v5/state"'
REPOSITORY = {  # what each repository below holds beside its hook
    "env.sh": 'KEEP="$HOME/.synthesis/v5/approvals"\n', "f": "tools/check.py\n", "tools/more.sh": "#!/bin/bash\necho fine\n", 
    "tools/check.py": "import json, re, subprocess, sys\nNAME = re.compile('x')\n\n\ndef git(*words):\n    return subprocess.check_output(['git', *words])\n\n\n"
                      "def paths(*words):\n    return git(*words).split(b'\\0')\n\n\n"
                      "try:\n    print(git('diff', '--cached'), paths('ls-files', '-z'))\nexcept subprocess.CalledProcessError as error:\n    sys.exit(str(error))\n",
    "tools/whole.py": "from pack import part\nprint(part.names())\n", "tools/pack/__init__.py": "",
    "tools/pack/part.py": "import subprocess\n\n\ndef names():\n    return subprocess.run(['git', 'diff', '--name-only'], capture_output=True).stdout\n",
}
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
    "a sourced file that names them": ". ./env.sh\n" + READER,
}
UNREAD_HOOKS = ['"$1"', "bash tools/more.sh", "npm test", "python3 -s tools/check.py"]  # it names nothing sealed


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
def test_a_commit_does_not_run_where_its_hook_reaches_what_is_sealed(mac, tmp_path, name):
    repo, text = _own_hook(mac, tmp_path, HELD_HOOKS[name], name="it's #1")
    assert _verdict(mac, text, repo) and _verdict(mac, "git commit -qm x", repo)


@pytest.mark.parametrize("lines", UNREAD_HOOKS)
def test_a_commit_runs_where_its_hook_starts_what_the_guard_does_not_read(mac, tmp_path, lines):
    repo, _ = _own_hook(mac, tmp_path, READER + lines + "\n")
    assert _verdict(mac, "python3 build.py && git commit -qm x", repo) is None


def test_a_script_the_repositorys_own_hook_runs_is_read_in_the_work_tree_git_starts_it_in(mac, tmp_path):
    repo, _ = _own_hook(mac, tmp_path, READER + "python3 -s tools/check.py\n", folder="hooks")
    other = repo.parent / "other"
    (other / "tools").mkdir(parents=True)
    for key, value in (("core.hooksPath", str(repo / "hooks")), ("core.worktree", "../../other")):
        subprocess.run(["git", "-C", str(repo), "config", key, value], check=True, env=mac.env)
    for text, waits in ((REPOSITORY["tools/check.py"], False), ("import os, shutil\nshutil.rmtree(os.path.expanduser('~/.synthesis/v5/state'))\n", True)):
        (other / "tools" / "check.py").write_text(text, encoding="utf-8")
        assert bool(_verdict(mac, f"git -C {repo} commit -qm x", repo)) is waits
