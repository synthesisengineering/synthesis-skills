"""A commit in a repository whose own pre-commit hook runs one of the release's scripts, judged as if the hook's lines were
typed. In a file of its own since 5.81.1: with the tests of the runtime's scripts, whose Mac it borrows, it made the
longest group of the test run, which was cut off at its time limit twice on 2026-12-25."""

from __future__ import annotations

import re
import subprocess

import pytest

from test_runtime_skill_scripts import FETCHER, ROOT, _verdict, _work, mac  # noqa: F401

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
