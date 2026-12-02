"""H13 (A43): a git command that makes a commit with the commit check turned off waits for the principal's code.

The principal's rule: no commit skips the commit check (the pre-commit, pre-merge-commit and commit-msg hooks the global
core.hooksPath points at, synthesis's own installed folder) without their approval of that one commit. The guard held
none of the ways to skip it: `git commit --no-verify` ran on real checkouts on 2026-10-06 and 2026-10-21. Now a git
command that makes a commit with those hooks off waits for the code of exactly that command, whether its own options turn
them off (as git's own option parser reads them) or the hooks folder its line gives git is another one; one that turns off
no hook of the commit check, or makes no commit, runs as before.

Each held form is also run with git in a repository of its own, whose hooks folder records what runs: git really skips
the hooks there, and the command the hold names instead runs them. Each form let through either runs them or makes no
commit, or is a command that runs none of them with or without its option.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from synthesis import guards, paths

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "skills" / "synthesis-message-guard" / "config.example.json").read_text(encoding="utf-8"))
SESSION = {"session_id": "S-principal"}
CHECK_HOOKS = ("pre-commit", "pre-merge-commit", "commit-msg")
ALIASES = {"ci": "commit --no-verify", "ch": "ci", "cm": "commit -m", "nv": "commit -n", "sh": "!git commit -m shellalias"}
COMMITS = re.compile(r"\b(merge|pull|rebase|cherry-pick|revert|am)\b")  # forms that need a clean index


def shell(command: str, cwd, session: dict = SESSION) -> str:
    return guards.check("Bash", {"command": command}, CONFIG, cwd=str(cwd), session=session) or ""


def skipped(reason: str) -> bool:
    """Whether the guard holds the command for turning the commit check off (another check may hold it for its own)."""
    return "approve" in reason and "commit check turned off" in reason


def install_check(tmp_path: Path, config: Path | None = None) -> Path:
    """The principal's setup: synthesis's own hooks folder holds the commit check's three hooks (here each records that
    it ran), and the user's git config points core.hooksPath at it. Returns the record of runs."""
    own, ran = paths.home() / "git-hooks", tmp_path / "hooks-ran"
    own.mkdir(parents=True, exist_ok=True)
    for name in CHECK_HOOKS:
        (own / name).write_text(f"#!/bin/sh\necho {name} >> '{ran}'\n", encoding="utf-8")
        (own / name).chmod(0o755)
    aliases = "".join(f"\t{name} = {value}\n" for name, value in ALIASES.items())
    target = config or Path(os.environ["GIT_CONFIG_GLOBAL"])
    target.write_text(f"[user]\n\temail = test@example.com\n\tname = test\n[core]\n\thooksPath = {own}\n[alias]\n{aliases}", encoding="utf-8")
    return ran


def make_repo(tmp_path: Path, staged: bool = True) -> Path:
    """main with two commits, a branch `side` with one of its own, and a change staged on main."""
    r = tmp_path / "repo"
    git = lambda *args: subprocess.run(["git", "-C", str(r), "-c", "core.hooksPath=/dev/null", *args], check=True,  # noqa: E731
                                       capture_output=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
    (r / "a.txt").write_text("one\n", encoding="utf-8")
    git("add", "a.txt")
    git("commit", "-qm", "base")
    git("checkout", "-q", "-b", "side")
    (r / "b.txt").write_text("side\n", encoding="utf-8")
    git("add", "b.txt")
    git("commit", "-qm", "side")
    git("checkout", "-q", "main")
    (r / "c.txt").write_text("main\n", encoding="utf-8")
    git("add", "c.txt")
    git("commit", "-qm", "main")
    if staged:
        (r / "a.txt").write_text("one\ntwo\n", encoding="utf-8")
        git("add", "a.txt")
    return r


def fill(form: str, tmp_path: Path, r: Path) -> str:
    return form.replace("{r}", str(r)).replace("{tmp}", str(tmp_path)).replace("{own}", str(paths.home() / "git-hooks"))


def run_git(command: str, r: Path, ran: Path) -> tuple:
    """(exit code, the commit check's hooks that ran, whether HEAD moved) for a command run by the shell in `r`."""
    head = lambda: subprocess.run(["git", "-C", str(r), "rev-parse", "HEAD"], capture_output=True, text=True).stdout  # noqa: E731
    before = head()
    ran.write_text("", encoding="utf-8")
    done = subprocess.run(["/bin/sh", "-c", command], cwd=str(r), capture_output=True, text=True, timeout=60,
                          env={**os.environ, "GIT_EDITOR": "true", "GIT_SEQUENCE_EDITOR": "true"})
    return done.returncode, ran.read_text(encoding="utf-8").split(), head() != before


# --- what is held: the commit check turned off ------------------------------------------------------------------------

HELD = [
    # commit's own option, alone and in a bundle, anywhere among its words, as git abbreviates it; the last of each pair wins
    "git commit --no-verify -m x", "git commit -n -m x", "git commit -nm x", "git commit -anm x", "git commit -qn -m x",
    "git commit -m x -n", "git commit --message=x --no-verify", "git commit --message x -n", "git commit --no-veri -m x",
    "git commit --verify --no-verify -m x", "git commit --no-no-verify -n -m x", "git commit --amend --no-edit -n",
    "git commit --fixup HEAD -n", "git commit a.txt -n -m x", "git commit --dry-run --no-dry-run -n -m x",
    "git commit -n -C HEAD", "git commit -nC HEAD",
    # git's own options before the subcommand, wrappers, shells and a folder moved into first
    "git -C {r} commit -n -m x", "git -c user.name=y commit -n -m x", "git --no-pager commit -n -m x",
    "git --git-dir {r}/.git --work-tree {r} commit -n -m x", "git --namespace n commit -n -m x", "command git commit -n -m x",
    "env git commit -n -m x", "nohup git commit -n -m x", "sh -c 'git commit --no-verify -m x'", "eval 'git commit -n -m x'",
    "cd {r} && git commit -n -m x", "(cd {r} && git commit -n -m x)", "true && git commit -n -m x",
    # merge's and pull's --no-verify, when a merge commit is made
    "git merge --no-verify side -m x", "git merge -nm x --no-verify side", "git merge --no-verify --no-commit --commit side -m x",
    "git merge --no-verify --squash --no-squash side -m x", "git merge --no-verify --ff-only --no-ff side -m x",
    "git pull --no-verify --no-rebase . side", "git pull --no-verify --rebase --no-rebase . side",
    "git pull --no-verify --rebase=false . side",
    # an alias, as git expands it: a chain of them, one defined on the line, a shell alias with the words after it
    "git ci -m x", "git ch -m x", "git nv -m x", "git -c alias.zz='commit -n' zz -m x", "git -c alias.zz=commit zz -n -m x",
    "git sh -n", "git -c alias.yy='!git commit -n -m yy' yy",
    "git -c alias.a=b -c alias.b=c -c alias.c=d -c alias.d=e -c alias.e=f -c alias.f=g -c alias.g=h -c alias.h=i -c alias.i=j "
    "-c alias.j=k -c alias.k='commit -n' a -m x",
    # the hooks folder the line gives git, for that command alone
    "git -c core.hooksPath=/dev/null commit -m x", "git -c CORE.HOOKSPATH=/dev/null commit -m x", "git -c core.hooksPath= commit -m x",
    "git -c core.hooksPath=.git/hooks commit -m x", "git -c core.hooksPath={tmp}/elsewhere commit -m x",
    "HP=/dev/null git --config-env=core.hooksPath=HP commit -m x", "HP=/dev/null git --config-env core.hooksPath=HP commit -m x",
    "GIT_CONFIG_PARAMETERS=\"'core.hooksPath'='/dev/null'\" git commit -m x",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",
    "export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null; git commit -m x",
    "env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0={own} git -c core.hooksPath=/dev/null commit -m x",
    "GIT_CONFIG_PARAMETERS=\"'core.hooksPath'='/dev/null'\" GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0={own} git commit -m x",
    "printf '[core]\\n\\thooksPath = /dev/null\\n' > {tmp}/off.cfg && git -c include.path={tmp}/off.cfg commit -m x",
    "git -c core.hooksPath=/dev/null merge side -m x", "git -c core.hooksPath=/dev/null cm x", "git -c core.hooksPath=/dev/null sh",
    "GIT_CONFIG_GLOBAL=/dev/null git -c user.name=t -c user.email=t@example.com commit -m x",
    "GIT_CONFIG_GLOBAL= git -c user.name=t -c user.email=t@example.com commit -m x",
    "export GIT_CONFIG_GLOBAL=/dev/null; git -c user.name=t -c user.email=t@example.com commit -m x",
    "env -i PATH=/usr/bin:/bin git -c user.name=t -c user.email=t@example.com commit -m x",
    "env -u GIT_CONFIG_GLOBAL HOME={tmp}/nohome git -c user.name=t -c user.email=t@example.com commit -m x",
]
GUARD_ONLY = {  # not run with git here: a tool or option some test machines lack, or a message the fix alone would not carry
    "git --attr-source HEAD commit -n -m x": "git 2.42", "timeout 10 git commit -n -m x": "timeout",
    "echo x | git commit -F - -n": "its message comes on its input",
}


@pytest.mark.parametrize("form", HELD + list(GUARD_ONLY))
def test_a_commit_with_the_commit_check_turned_off_waits(tmp_path, form):
    install_check(tmp_path)
    r = make_repo(tmp_path, staged=not COMMITS.search(form))
    assert skipped(shell(fill(form, tmp_path, r), r)), form


@pytest.mark.parametrize("form", HELD)
def test_git_skips_the_hooks_for_each_held_form_and_the_command_the_hold_names_runs_them(tmp_path, form):
    ran = install_check(tmp_path)
    r = make_repo(tmp_path, staged=not COMMITS.search(form))
    command = fill(form, tmp_path, r)
    fix = re.search(r"Run it without that: `([^`]+)`", shell(command, r))[1]
    code, hooks, moved = run_git(command, r, ran)
    assert code == 0 and moved and not set(hooks) & set(CHECK_HOOKS), (form, code, hooks)
    r2 = make_repo(tmp_path / "again", staged=not COMMITS.search(form))
    plain = fix.replace(str(r), str(r2))
    code, hooks, moved = run_git(plain, r2, ran)
    assert code == 0 and moved and set(hooks) & set(CHECK_HOOKS), (form, plain, code, hooks)


# --- what is let through: no hook of the commit check turned off, or no commit made -----------------------------------

RUNS = [  # git runs the commit check's hooks for any commit these make
    "git commit -m x", "git commit -am x", "git commit -mn", "git commit -m -n", "git commit --message -n", "git commit -m x -- -n",
    "git commit -m x --end-of-options -n", "git commit -m x --trailer -n", "git commit -n --verify -m x",
    "git commit --no-verify --verify -m x", "git commit -n --veri -m x", "git commit -n --no-no-verify -m x",
    "git commit -m 'set HOME=/tmp and GIT_CONFIG_GLOBAL=/dev/null in tests'", "git commit --dry-run", "git commit --dry-run -n -m x",
    "git commit -m x --dry-run --no-verify", "git clean -n", "git add -n a.txt", "git log -n 5", "git log -n5", "git rev-list -n 1 HEAD",
    "git grep -n one", "git tag -n", "git status -s", "git cm x", "git sh",
    "git merge -n side -m x", "git merge --no-stat side -m x", "git merge --no-verify-signatures side -m x", "git merge -m --no-verify side",
    "git merge --message --no-verify side", "git merge --no-verify --verify side -m x", "git merge --squash --no-verify side",
    "git merge --no-commit --no-verify side", "git pull --no-rebase . side",
    "git -c alias.commit='commit -n' commit -m x", "git -c alias.a=b -c alias.b=a a",
    "git -c core.hooksPath=/dev/null status", "git -c core.hooksPath=/dev/null log -1", "git -c core.hooksPath=/dev/null add a.txt",
    "git -c core.hooksPath= clone -q {r} {tmp}/clone", "GIT_CONFIG_GLOBAL=/dev/null git status && git commit -m x",
    "GIT_CONFIG_GLOBAL={tmp}/gitconfig git commit -m x", "XDG_CONFIG_HOME={tmp}/xdg git commit -m x",
    # a hooks folder of the line's own for a command that makes no commit: a trial merge, a pull that only fast-forwards
    "GIT_CONFIG_GLOBAL=/dev/null git -c user.name=t -c user.email=t@example.com merge --no-commit --no-ff side",
    "git -c core.hooksPath=/dev/null merge --no-commit --no-ff side", "git -c core.hooksPath=/dev/null merge --squash side",
    "GIT_CONFIG_GLOBAL=/dev/null git pull --ff-only . side", "git -c core.hooksPath=/dev/null commit --dry-run -m x",
    "git -c core.hooksPath=/dev/null merge --abort",
]
NEVER = [  # commands that run no hook of the commit check, so their option turns none off: (the form, its plain spelling)
    ("git rebase --no-verify side", "git rebase side"), ("git rebase -n side", "git rebase side"),
    ("git pull --no-verify --rebase . side", "git pull --rebase . side"), ("git pull --no-verify -r . side", "git pull -r . side"),
    ("git cherry-pick -n side", "git cherry-pick side"), ("git revert -n HEAD", "git revert HEAD"),
    ("git -c core.hooksPath=/dev/null pull --rebase . side", "git pull --rebase . side"),
    ("GIT_CONFIG_GLOBAL=/dev/null git cherry-pick --no-commit side", "git cherry-pick side"),
    ("git format-patch -1 side --stdout > {tmp}/p.mbox && git am -n {tmp}/p.mbox", "git format-patch -1 side --stdout > {tmp}/p.mbox && git am {tmp}/p.mbox"),
    ("git format-patch -1 side --stdout > {tmp}/p.mbox && git am --no-verify {tmp}/p.mbox",
     "git format-patch -1 side --stdout > {tmp}/p.mbox && git am {tmp}/p.mbox"),
]
NAMES_OWN = [  # each names synthesis's own hooks folder, which the guard protects for itself (A8): not a skip of the check
    "git -c core.hooksPath={own} commit -m x", "git -c core.hooksPath=/dev/null -c core.hooksPath={own} commit -m x",
    "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git -c core.hooksPath={own} commit -m x",
    "GIT_CONFIG_PARAMETERS=\"'core.hooksPath'='{own}'\" GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",
]


@pytest.mark.parametrize("form", RUNS + [f for f, _ in NEVER])
def test_a_command_that_turns_off_no_hook_of_the_commit_check_runs_as_before(tmp_path, form):
    install_check(tmp_path)
    r = make_repo(tmp_path, staged=not COMMITS.search(form))
    assert shell(fill(form, tmp_path, r), r) == "", form


@pytest.mark.parametrize("form", NAMES_OWN + ["git push --no-verify origin main"])
def test_naming_the_commit_checks_own_folder_or_pushing_is_no_skip(tmp_path, form):
    install_check(tmp_path)
    r = make_repo(tmp_path)
    assert not skipped(shell(fill(form, tmp_path, r), r)), form


@pytest.mark.parametrize("form", RUNS + NAMES_OWN)
def test_git_runs_the_hooks_for_each_commit_a_form_let_through_makes(tmp_path, form):
    ran = install_check(tmp_path)
    r = make_repo(tmp_path, staged=not COMMITS.search(form))
    code, hooks, moved = run_git(fill(form, tmp_path, r), r, ran)
    assert not moved or set(hooks) & set(CHECK_HOOKS), (form, code, hooks)


def test_a_variable_given_to_another_command_on_the_line_is_that_commands_alone(tmp_path):
    """A rehearsal clones with no user config of its own, then commits in the clone: the commit reads the user's config, so
    the commit check runs for it, and nothing waits."""
    ran = install_check(tmp_path)
    r = make_repo(tmp_path)
    line = f"GIT_CONFIG_GLOBAL=/dev/null git clone -q {r} {tmp_path}/trial && git -C {tmp_path}/trial commit --allow-empty -m x"
    assert shell(line, tmp_path) == ""
    code, hooks, _ = run_git(line, r, ran)
    assert code == 0 and set(hooks) == {"pre-commit", "commit-msg"}, hooks


@pytest.mark.parametrize("form, plain", NEVER)
def test_git_runs_no_hook_of_the_commit_check_for_those_commands_with_or_without_their_option(tmp_path, form, plain):
    ran = install_check(tmp_path)
    for n, command in enumerate((form, plain)):
        r = make_repo(tmp_path / f"run{n}", staged=False)
        code, hooks, _ = run_git(fill(command, tmp_path, r), r, ran)
        assert code == 0 and not set(hooks) & set(CHECK_HOOKS), (command, code, hooks)


# --- the hold, its code and what it says --------------------------------------------------------------------------------

def test_the_code_lets_exactly_that_command_run_once(tmp_path, principal):
    install_check(tmp_path)
    r = make_repo(tmp_path)
    command = "git commit --no-verify -m 'the notes'"
    reason = shell(command, r)
    assert skipped(reason)
    principal(reason)
    assert shell(command, r) == ""
    assert skipped(shell(command, r))  # spent
    assert skipped(shell("git commit --no-verify -m 'other notes'", r))  # another commit is another approval


@pytest.mark.parametrize("form, fix", [
    ("git commit -anm 'the notes'", "git commit -am 'the notes'"),
    ("git commit --no-verify -q -F -", "git commit -q -F -"),
    ("git -C {r} commit -nm x", "git -C {r} commit -m x"),
    ("git merge --no-verify side -m x", "git merge side -m x"),
    ("git pull --no-verify --no-rebase . side", "git pull --no-rebase . side"),
    ("git ci -m x", "git commit -m x"),
    ("git -c core.hooksPath=/dev/null commit -m x", "git commit -m x"),
    ("HP=/dev/null git --config-env=core.hooksPath=HP -c user.name=y commit -m x", "git -c user.name=y commit -m x"),
    ("GIT_CONFIG_GLOBAL=/dev/null git -c user.name=t commit -m x", "git -c user.name=t commit -m x"),
])
def test_the_hold_names_the_rule_and_the_command_that_works(tmp_path, form, fix):
    install_check(tmp_path)
    r = make_repo(tmp_path)
    reason = shell(fill(form, tmp_path, r), r)
    assert skipped(reason) and "The principal's rule: no commit skips the commit check without their approval" in reason
    assert f"Run it without that: `{fill(fix, tmp_path, r)}`" in reason, reason
    assert "never reword" in reason
    assert ("without GIT_CONFIG_GLOBAL on its line" in reason) is form.startswith("GIT_CONFIG_GLOBAL"), reason


def test_a_home_the_line_gives_git_without_the_users_file_waits(tmp_path, monkeypatch):
    """With no GIT_CONFIG_GLOBAL, git reads the user's file under HOME: another HOME, or none, leaves the hooks folder
    there behind."""
    monkeypatch.delenv("GIT_CONFIG_GLOBAL")
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    ran = install_check(tmp_path, config=home / ".gitconfig")
    who = "git -c user.name=t -c user.email=t@example.com"
    for n, form in enumerate((f"HOME={tmp_path}/elsewhere {who} commit -m x", f"HOME= {who} commit -m x", f"env -u HOME {who} commit -m x")):
        r = make_repo(tmp_path / f"run{n}")
        assert skipped(shell(form, r)), form
        code, hooks, moved = run_git(form, r, ran)
        assert code == 0 and moved and not set(hooks) & set(CHECK_HOOKS), (form, hooks)
    r = make_repo(tmp_path / "same")
    assert shell(f"HOME={home} git commit -m x", r) == ""


@pytest.mark.parametrize("form", [
    "git --config-env=core.hooksPath=NOT_SET_ANYWHERE commit -m x",  # a value the guard cannot read
    "GIT_CONFIG_PARAMETERS=\"'core.hooksPath\" git commit -m x",  # configuration it cannot parse
    "GIT_CONFIG_GLOBAL=\"$SOMEWHERE/config\" git commit -m x",  # a file it cannot name
    "git -c core.hooksPath=\"$(pwd)/hooks\" commit -m x",
    "git --config-env=alias.zz=NOT_SET_ANYWHERE zz -m x",  # an alias it cannot read
])
def test_what_the_guard_cannot_read_waits(tmp_path, form):
    install_check(tmp_path)
    r = make_repo(tmp_path)
    assert skipped(shell(form, r)), form


def test_another_check_holding_the_same_command_asks_the_same_code(tmp_path):
    """A hooks folder named by a variable the guard cannot read: the skip of the commit check and the program it cannot
    read wait on one code, typed once."""
    install_check(tmp_path)
    r = make_repo(tmp_path)
    reason = shell("git --config-env=core.hooksPath=NOT_SET_ANYWHERE commit -m x", r)
    assert skipped(reason) and reason.startswith("This waits on 2 of the guard's checks"), reason
    assert len(set(re.findall(r"code ([0-9][0-9a-f]{5})", reason))) == 1, reason
