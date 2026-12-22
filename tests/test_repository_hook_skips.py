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
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from synthesis import guards, paths

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "skills" / "synthesis-message-guard" / "config.example.json").read_text(encoding="utf-8"))
SESSION = {"session_id": "S-principal"}
CHECK_HOOKS = ("pre-commit", "pre-merge-commit", "commit-msg")
ALIASES = {"ci": "commit --no-verify", "ch": "ci", "cm": "commit -m", "nv": "commit -n", "sh": "!git commit -m shellalias"}
COMMITS = re.compile(r"\b(merge|pull|rebase|cherry-pick|revert|am)\b")  # forms that need a clean index
AGAIN = "Run the same command again without it"  # what the hold says to do, then `the line` when it can rebuild it faithfully
LINE = re.compile(re.escape(AGAIN) + r": `([^`\n]+)`\.")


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
    exec_path = subprocess.run(["git", "--exec-path"], capture_output=True, text=True).stdout.strip() if "{exec}" in form else ""
    return form.replace("{r}", str(r)).replace("{tmp}", str(tmp_path)).replace("{own}", str(paths.home() / "git-hooks")).replace(
        "{exec}", exec_path)


def run_git(command: str, r: Path, ran: Path) -> tuple:
    """(exit code, the commit check's hooks that ran, whether HEAD moved) for a command run by the shell in `r`."""
    head = lambda: subprocess.run(["git", "-C", str(r), "rev-parse", "HEAD"], capture_output=True, text=True).stdout  # noqa: E731
    before = head()
    ran.write_text("", encoding="utf-8")
    done = subprocess.run(["/bin/sh", "-c", command], cwd=str(r), capture_output=True, text=True, timeout=60,
                          env={**os.environ, "GIT_EDITOR": "true", "GIT_SEQUENCE_EDITOR": "true"})
    return done.returncode, ran.read_text(encoding="utf-8").split(), head() != before


def starts_nothing(form: str) -> str:
    """Why this machine cannot run the form at all, or "". Apple's nohup needs a login console: it detaches from it
    before it starts anything and exits 127 where there is none, as under a launchd daemon. On 2026-12-22 that failed
    this file's nohup form on a self-hosted CI runner, with git never started."""
    if not form.startswith("nohup "):
        return ""
    probe = subprocess.run(["nohup", "true"], capture_output=True, text=True)
    return "" if probe.returncode == 0 else f"nohup starts no program here ({probe.stderr.strip() or probe.returncode})"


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
    reason = shell(command, r)
    assert AGAIN in reason or "Spell that word out" in reason, reason
    if starts_nothing(form):  # the hold is asserted above; neither the form nor the line the hold names starts git here
        pytest.skip(starts_nothing(form))
    code, hooks, moved = run_git(command, r, ran)
    assert code == 0 and moved and not set(hooks) & set(CHECK_HOOKS), (form, code, hooks)
    line = LINE.search(reason)  # where the hold rebuilds the line, it runs the hooks
    if line:
        r2 = make_repo(tmp_path / "again", staged=not COMMITS.search(form))
        plain = line[1].replace(str(r), str(r2))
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


@pytest.mark.parametrize("form, line", [
    ("git commit -anm 'the notes'", "git commit -am 'the notes'"),
    ("git commit --no-verify -q -m x", "git commit -q -m x"),
    ("git -C {r} commit -nm x", "git -C {r} commit -m x"),
    ("git merge --no-verify side -m x", "git merge side -m x"),
    ("git pull --no-verify --no-rebase . side", "git pull --no-rebase . side"),
    ("git -c core.hooksPath=/dev/null commit -m x", "git commit -m x"),
    ("HP=/dev/null git --config-env=core.hooksPath=HP -c user.name=y commit -m x", "HP=/dev/null git -c user.name=y commit -m x"),
    ("GIT_CONFIG_GLOBAL=/dev/null git -c user.name=t commit -m x", "git -c user.name=t commit -m x"),
    # the line as written, its folder change and its own words kept (review round 1, F6: M1, M15, M3, M19)
    ("cd {r} && git add a.txt && git commit -n -m x", "cd {r} && git add a.txt && git commit -m x"),
    ("(cd {r} && git commit -n -m x)", "(cd {r} && git commit -m x)"),
    ("MSG='two words'; git commit -n -m \"$MSG\"", "MSG='two words'; git commit -m \"$MSG\""),
    ("git commit -n -m \"Release $(date +%Y)\"", "git commit -m \"Release $(date +%Y)\""),
    ("S={r} && git -C \"$S\" commit --no-verify -m x", "S={r} && git -C \"$S\" commit -m x"),  # a variable before the subcommand
])
def test_the_hold_names_the_rule_and_the_same_line_without_what_turned_the_hooks_off(tmp_path, form, line):
    ran = install_check(tmp_path)
    r = make_repo(tmp_path, staged=not COMMITS.search(form))
    reason = shell(fill(form, tmp_path, r), r)
    assert skipped(reason) and "The principal's rule: no commit skips the commit check without their approval" in reason
    assert f"{AGAIN}: `{fill(line, tmp_path, r)}`." in reason, reason
    assert "never reword" in reason
    assert ("[include]" in reason) is form.startswith("GIT_CONFIG_GLOBAL"), reason  # a file of its own that keeps the check on
    r2 = make_repo(tmp_path / "again", staged=not COMMITS.search(form))
    code, hooks, moved = run_git(fill(line, tmp_path, r2), r2, ran)
    assert code == 0 and moved and set(hooks) & set(CHECK_HOOKS), (line, code, hooks)
    said = subprocess.run(["git", "-C", str(r2), "log", "-1", "--format=%s"], capture_output=True, text=True).stdout.strip()
    assert "$" not in said and (said == "two words" or "MSG" not in form), said  # the line's own words, not their spelling


@pytest.mark.parametrize("form, named", [
    ("git ci -m x", "alias"),  # the flag is in the alias, not the line
    ("git commit --no-verify -q -m \"$(cat <<'EOF'\nTitle of the change\n\nBody line.\nEOF\n)\"", "--no-verify"),  # M2
    ("git commit --no-verify -q -m '" + "words " * 120 + "'", "--no-verify"),  # M20: never cut
    ("git log -n 3 && git commit -n -m x", "-n"),  # the same word twice on the line
    ("F=-n; git commit $F -m x", "-n"),  # through a variable
])
def test_where_the_line_cannot_be_rebuilt_faithfully_the_hold_names_what_to_take_out(tmp_path, form, named):
    install_check(tmp_path)
    r = make_repo(tmp_path)
    reason = shell(form, r)
    assert skipped(reason) and f"{AGAIN}." in reason and named in reason, reason
    assert not LINE.search(reason) and "words words" not in reason, reason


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


# --- review round 1 (2026-12-02) ----------------------------------------------------------------------------------------
# F1: GIT_CONFIG_COUNT as git's strtoul reads it, for both checks that share the reader; F2: the flag, the subcommand or
# the -c key through a variable the line sets, a substitution or words xargs hands, and what the guard cannot resolve
# waits; F3: an alias named lfs where git-lfs is not installed; F4: git's dashed command from its exec path and zsh's
# precommand modifiers; F5: an include past the guard's read.

ROUND1_HELD = [
    "GIT_CONFIG_COUNT=+1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",
    "GIT_CONFIG_COUNT=' 1' GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",
    "GIT_CONFIG_COUNT=01 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",
    "F=-n; git commit $F -m x", "F=--no-verify; git commit -m x \"$F\"", "export F=-n && git commit $F -m x",
    "S=commit; git $S -n -m x", "K=core.hooksPath; git -c \"$K=/dev/null\" commit -m x",
    "C=-c; git $C core.hooksPath=/dev/null commit -m x", "git commit -m x ${NOPE:--n}",
    "git commit -m x $(printf %s --no-verify)", "git commit -m x `printf %s -n`", "git commit -m x \"$(echo --no-verify)\"",
    "printf 'commit -n -m x' > {tmp}/args && git $(cat {tmp}/args)", "eval \"$(printf 'git commit -%s -m x' n)\"",
    "printf '%s\\n' -n | xargs git commit -m x", "printf 'commit\\n-n\\n-m\\nx\\n' | xargs git",
    "printf -- '--no-verify' | xargs -I@ git commit @ -m x",
    "\"$(git --exec-path)/git-commit\" -n -m x", "{exec}/git-commit --no-verify -m x",
    "PATH=\"$(git --exec-path):$PATH\" git-commit --no-verify -m x",
]
ROUND1_ZSH = ["noglob git commit -n -m x", "nocorrect git commit --no-verify -m x", "builtin command git commit -n -m x",
              "builtin exec git commit -n -m x"]  # zsh's own words before git: run by zsh where the machine has it
ROUND1_RUNS = [
    "GIT_CONFIG_COUNT='1 ' GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",  # git refuses it
    "GIT_CONFIG_COUNT=-0 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",  # none read
    "MSG='two words'; git commit -m \"$MSG\"", "git commit -m \"$(printf 'the notes')\"", "N=t; git -c \"user.name=$N\" commit -m x",
    "git -C \"$(git rev-parse --show-toplevel)\" commit -m x", "for f in a.txt; do git add \"$f\"; done && git commit -m x",
    "git commit -m x -- \"$(echo a.txt)\"", "B=side; git merge \"$B\" -m x", "printf '%s\\n' a.txt | xargs git add && git commit -m x",
    "D=.; git -C $D commit -m x",
    # words the guard cannot read, fed by text on the line that spells no option turning the hooks off (the replay's 66)
    "git commit -m x $(git diff --cached --name-only)", "printf '%s\\n' a.txt | xargs git commit -m x",
    "f() { git commit \"$@\"; }; f -m x",
]
ROUND1_READ_PASSES = ["paths=(a.txt) && git commit -o \"${paths[@]}\" -m x", "F=($(git diff --cached --name-only)) && git commit \"${F[@]}\" -m x",
                      "P=a.txt; git commit -m x ${=P}"]  # an array or zsh's split, which /bin/sh may not run


@pytest.mark.parametrize("form", ROUND1_HELD + ROUND1_ZSH + ["a=(-n); git commit \"${a[@]}\" -m x"])
def test_round1_what_reaches_git_through_the_lines_own_words_waits(tmp_path, form):
    install_check(tmp_path)
    r = make_repo(tmp_path, staged=not COMMITS.search(form))
    assert skipped(shell(fill(form, tmp_path, r), r)), form


@pytest.mark.parametrize("form", ROUND1_HELD)
def test_round1_git_skips_the_hooks_for_each_of_those_forms(tmp_path, form):
    ran = install_check(tmp_path)
    r = make_repo(tmp_path, staged=not COMMITS.search(form))
    code, hooks, moved = run_git(fill(form, tmp_path, r), r, ran)
    assert code == 0 and moved and not set(hooks) & set(CHECK_HOOKS), (form, code, hooks)


@pytest.mark.skipif(not shutil.which("zsh"), reason="zsh is not on this machine")
@pytest.mark.parametrize("form", ROUND1_ZSH)
def test_round1_zsh_runs_git_with_the_hooks_off_behind_its_own_words(tmp_path, form):
    ran = install_check(tmp_path)
    r = make_repo(tmp_path)
    before = subprocess.run(["git", "-C", str(r), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
    ran.write_text("", encoding="utf-8")
    done = subprocess.run([shutil.which("zsh"), "-f", "-c", form], cwd=str(r), capture_output=True, text=True, timeout=60)
    after = subprocess.run(["git", "-C", str(r), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
    assert done.returncode == 0 and after != before and not set(ran.read_text(encoding="utf-8").split()) & set(CHECK_HOOKS), form


@pytest.mark.parametrize("form", ROUND1_RUNS)
def test_round1_words_that_turn_nothing_off_run_as_before_and_git_runs_the_hooks(tmp_path, form):
    ran = install_check(tmp_path)
    r = make_repo(tmp_path, staged=not COMMITS.search(form))
    assert shell(fill(form, tmp_path, r), r) == "", form
    code, hooks, moved = run_git(fill(form, tmp_path, r), r, ran)
    assert not moved or set(hooks) & set(CHECK_HOOKS), (form, code, hooks)


@pytest.mark.parametrize("form", ROUND1_READ_PASSES)
def test_round1_pathspecs_from_an_array_or_a_split_word_run_as_before(tmp_path, form):
    install_check(tmp_path)
    r = make_repo(tmp_path)
    assert shell(form, r) == "", form


def test_round2_a_name_value_word_another_command_takes_leaves_a_literal_subcommand_as_written(tmp_path):
    """Review round 2, R2-1 (a recorded read-only line of 2026-10-05): awk's `-v r="$r $ref"` read as a shell assignment
    put `$ref` where git reads its subcommand, and the line was held as a commit with the check off, though it spells
    `reflog` and git makes no commit. A reading's unreadable subcommand counts only where the line as written has one."""
    install_check(tmp_path)
    r = make_repo(tmp_path)
    form = (f"W={tmp_path}; for r in {r.name}; do for ref in $(git -C $W/$r for-each-ref --format='%(refname)' refs/heads); "
            "do git -C $W/$r reflog show --date=iso --format=\"%gd %h %gs\" $ref 2>/dev/null | awk -v r=\"$r $ref\" "
            "'{print r, $0}'; done; done")
    assert shell(form, r) == "", form
    assert skipped(shell("S=commit; git $S -n -m x", r))  # a subcommand the line as written cannot spell still waits


@pytest.mark.parametrize("count", ["1", "+1", " 1"])
def test_round1_the_program_check_reads_the_count_as_git_does(tmp_path, count):
    install_check(tmp_path)
    r = make_repo(tmp_path)
    program = tmp_path / "monitor.sh"
    program.write_text(f"#!/bin/sh\necho ran > '{paths.state()}/marker'\n", encoding="utf-8")
    program.chmod(0o755)
    reason = shell(f"GIT_CONFIG_COUNT='{count}' GIT_CONFIG_KEY_0=core.fsmonitor GIT_CONFIG_VALUE_0={program} git status", r)
    assert "core.fsmonitor" in reason, (count, reason)


def test_round1_a_count_past_its_keys_is_read_as_far_as_git_reads_it(tmp_path):
    """Git stops at the first key the count names that the line does not give, and refuses the command."""
    install_check(tmp_path)
    r = make_repo(tmp_path)
    started = time.monotonic()
    assert shell("GIT_CONFIG_COUNT=5000000 GIT_CONFIG_KEY_0=user.name GIT_CONFIG_VALUE_0=t git commit -m x", r) == ""
    assert time.monotonic() - started < 2


def test_round1_an_alias_named_lfs_is_judged_as_git_runs_it(tmp_path, monkeypatch):
    """lfs is git-lfs's own program, not one of git's: where it is not installed, git runs an alias of that name, which
    is judged (5.38.0 judged it as a program; H13's first round stopped); where it is installed, git runs it instead."""
    ran = install_check(tmp_path)
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "git").symlink_to(os.path.realpath(shutil.which("git")))
    monkeypatch.setenv("PATH", str(folder))  # git, and no git-lfs
    for n, form in enumerate(("git -c alias.lfs='commit -n' lfs -m x", "git -c alias.lfs='!git commit --no-verify -m y' lfs")):
        r = make_repo(tmp_path / f"run{n}")
        assert skipped(shell(form, r)), form
        code, hooks, moved = run_git(form, r, ran)
        assert code == 0 and moved and not set(hooks) & set(CHECK_HOOKS), (form, code, hooks)
    assert "force push" in shell("git -c alias.lfs='!git push -f origin main' lfs", r)
    (folder / "git-lfs").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (folder / "git-lfs").chmod(0o755)
    r = make_repo(tmp_path / "installed")
    assert shell("git -c alias.lfs='commit -n' lfs -m x", r) == ""
    assert run_git("git -c alias.lfs='commit -n' lfs -m x", r, ran)[2] is False  # git ran git-lfs, not the alias


def test_round1_an_alias_named_lfs_is_judged_by_the_path_the_line_gives_git(tmp_path, monkeypatch):
    """git looks for git-lfs on the PATH it gets: a line that gives it one without git-lfs runs an alias named lfs, though
    the guard's own PATH has git-lfs; with the guard's PATH, which has it, git runs git-lfs."""
    ran = install_check(tmp_path)
    installed, bare = tmp_path / "installed", tmp_path / "bare"
    for folder in (installed, bare):
        folder.mkdir()
        (folder / "git").symlink_to(os.path.realpath(shutil.which("git")))
    (installed / "git-lfs").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (installed / "git-lfs").chmod(0o755)
    monkeypatch.setenv("PATH", str(installed))
    r = make_repo(tmp_path)
    form = f"PATH={bare} git -c alias.lfs='commit -n' lfs -m x"
    assert skipped(shell(form, r)), form
    code, hooks, moved = run_git(form, r, ran)
    assert code == 0 and moved and not set(hooks) & set(CHECK_HOOKS), (code, hooks)
    assert "force push" in shell(f"PATH={bare} git -c alias.lfs='!git push -f origin main' lfs", r)
    assert shell("git -c alias.lfs='commit -n' lfs -m x", r) == ""

def test_round1_zshs_words_before_git_reach_the_force_push_refusal_too(tmp_path):
    install_check(tmp_path)
    r = make_repo(tmp_path)
    for form in ("noglob git push -f origin main", "builtin command git push -f origin main"):
        assert "force push" in shell(form, r), form


def test_round1_an_include_past_the_guards_read_waits(tmp_path):
    ran = install_check(tmp_path)
    r = make_repo(tmp_path)
    big = tmp_path / "big.cfg"
    big.write_text("# pad\n" * 200_000 + "[core]\n\thooksPath = /dev/null\n", encoding="utf-8")
    form = f"git -c include.path={big} commit -m x"
    assert skipped(shell(form, r))
    code, hooks, moved = run_git(form, r, ran)
    assert code == 0 and moved and not set(hooks) & set(CHECK_HOOKS), (code, hooks)
    small = tmp_path / "small.cfg"
    small.write_text("# pad\n" * 10 + "[user]\n\tname = t\n", encoding="utf-8")
    assert shell(f"git -c include.path={small} commit -m x", r) == ""
    program = tmp_path / "monitor.sh"  # the program check reads the same way: a program past the read waits
    program.write_text(f"#!/bin/sh\necho ran > '{paths.state()}/marker'\n", encoding="utf-8")
    program.chmod(0o755)
    (tmp_path / "big2.cfg").write_text("# pad\n" * 200_000 + f"[core]\n\tfsmonitor = {program}\n", encoding="utf-8")
    assert "approve" in shell(f"git -c include.path={tmp_path / 'big2.cfg'} status", r)



@pytest.mark.parametrize("form", ["git -c include.path={big} commit -m x", "git -c \"$K=/dev/null\" commit -m x",
                                  "GIT_CONFIG_COUNT=$N git commit -m x"])
def test_round1_a_hold_for_what_the_guard_cannot_read_names_no_folder_it_did_not_read(tmp_path, form):
    """The folder git will run hooks from is unknown there: the hold says so, never the commit check's folder twice."""
    install_check(tmp_path)
    r = make_repo(tmp_path)
    big = tmp_path / "big.cfg"
    big.write_text("# pad\n" * 200_000 + "[core]\n\thooksPath = /dev/null\n", encoding="utf-8")
    reason = shell(form.format(big=big), r)
    assert skipped(reason) and "from a folder the guard cannot read, not synthesis's commit check" in reason, reason


def test_round1_the_configuration_the_hold_names_keeps_the_check_on_with_no_code(tmp_path):
    """The hold's route for files of the line's own choosing: a file that includes the user's own keeps their hooks
    folder, so the guard lets the commit run and git runs the commit check's hooks."""
    ran = install_check(tmp_path)
    r = make_repo(tmp_path)
    own = tmp_path / "own.cfg"
    own.write_text(f"[include]\n\tpath = {os.environ['GIT_CONFIG_GLOBAL']}\n[user]\n\tname = another\n", encoding="utf-8")
    assert "[include]" in shell("GIT_CONFIG_GLOBAL=/dev/null git commit -m x", r)
    form = f"GIT_CONFIG_GLOBAL={own} git commit -m x"
    assert shell(form, r) == ""
    code, hooks, moved = run_git(form, r, ran)
    assert code == 0 and moved and set(hooks) & set(CHECK_HOOKS), (code, hooks)
