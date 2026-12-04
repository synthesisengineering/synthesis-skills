"""The one way git starts while the guard judges a call (H1-F8, from the guard git audit of 2026-12-02).

Git runs programs its configuration names: a file-system monitor, hooks, filters, a transport, a credential helper and
a promisor remote's fetch. A repository's configuration, a file it includes, a worktree's own and the global one are
each an agent's to write, and git started such a program inside the guard's own call, with the hook's access and
outside any sandbox, before the verdict came back. So every git the judging path starts goes through `run`, which a
source lint holds (tests/test_guard_git_runs_nothing.py):

- the command: git with --no-replace-objects, core.fsmonitor=false and core.hooksPath=/dev/null on its own line, which
  outrank every configuration file and include;
- the environment: the caller's, without git's own variables but the two that say which configuration files the
  agent's own git reads, and without SSH_ASKPASS; no lazy fetch, no transport at all, no prompt, no optional lock, every
  trace off (a trace target a configuration names took a judged line's own words into the holds ledger, H9), and git's
  messages in the C locale, read as written; stdin closed, or given text;
- only subcommands that read and start no hook, filter or monitor, in their reading forms; anything else raises.

H9 asks git as a judged line sends it: `line` is that line's own -c pairs and the options that name another repository
(--git-dir, --work-tree, --namespace, --bare), placed after the switches and followed by them again, so the switches
stay on top of anything they set, an include included; `apart` is its variables that name another repository, index or
working tree, under the variables of its own. It also reads objects (cat-file --batch-check), a merge base, attributes
(check-attr) and a remote's URL after its rewriting (ls-remote --get-url, which exits without a connection).

It keeps the checkout's and the user's configuration, since the PR gate reads aliases, push settings and insteadOf as
the agent's own git will. Two kinds of call are narrower. ls-remote, the tag check's one network call, runs from the
root folder against an https URL with no configuration at all and no credential helper or askpass; a caller that must
reach no network sets OFFLINE (the machine review's classing), and the call then reaches nothing. With `own`, a git
directory of synthesis's own (the snapshot, checkout.py), git reads no configuration but that directory's, and may also
run status, diff --cached and the plumbing that writes a snapshot.
"""

from __future__ import annotations

import os

SWITCHES = ("--no-replace-objects", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null")
KEPT = ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")  # which configuration files the agent's own git reads
TRACES = ("GIT_TRACE", "GIT_TRACE2", "GIT_TRACE2_EVENT", "GIT_TRACE2_PERF", "GIT_TRACE_PACK_ACCESS", "GIT_TRACE_PACKET",
          "GIT_TRACE_PACKFILE", "GIT_TRACE_PERFORMANCE", "GIT_TRACE_SETUP", "GIT_TRACE_SHALLOW", "GIT_TRACE_CURL", "GIT_TRACE_FSMONITOR",
          "GIT_TRACE_REFS")  # each names a file git writes, above any configuration's target
QUIET = {"GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "", "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C",
         **dict.fromkeys(TRACES, "0")}
NO_CONFIG = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
ASKED = ("-c", "credential.helper=", "-c", "core.askPass=")  # the network call's: no helper, no askpass
GIVEN = frozenset(["GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"] + [
    f"GIT_{who}_{what}" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL", "DATE")])  # what `own` may be given
READS = frozenset("rev-parse config remote symbolic-ref show-ref for-each-ref grep show ls-remote cat-file merge-base check-attr".split())
APART = frozenset(("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR",
                   "GIT_NAMESPACE"))  # a judged line's variables that name another repository, index or working tree (H9)
SENDS = frozenset(("--git-dir", "--work-tree", "--namespace"))  # its options that do, each with its value; --bare and -c pairs too
OWN = READS - {"ls-remote"} | {"status", "diff", "write-tree", "read-tree", "update-index", "commit-tree"}
CONFIG_READS = frozenset({"--get", "--get-all", "--get-regexp", "--list", "-l"})
CONFIG_WRITES = frozenset({"--add", "--unset", "--unset-all", "--replace-all", "--rename-section", "--remove-section", "-e", "--edit"})
GREP_SHUT = ("-O", "--open-files-in-pager", "--textconv", "--recurse-submodules", "--no-index", "--cached")  # a pager, a driver, another repository
GREP_VALUES = frozenset({"-e", "-f", "-m", "--max-count", "--max-depth", "--threads", "-A", "-B", "-C", "--context"})
TAG_OPTIONS = frozenset({"--tags", "--refs", "--heads", "--quiet", "-q", "--exit-code"})
OFFLINE = False  # set by a caller that must reach no network: the network call then has no protocol either


class Refused(ValueError):
    """A git the judging path may not start: a subcommand, or a form of one, that may start a program."""


def refused(args, where: str, own: str = "", env: dict | None = None, line=(), apart: dict | None = None) -> str:
    """Why this git may not run on the judging path: '' when it may."""
    sub, rest = (args[0] if args else ""), list(args[1:])
    words = [w for w in rest if w.startswith("-")]
    if sub not in (OWN if own else READS):
        return f"git {sub or '(none)'} is not among the subcommands the judging path runs"
    if (env and not own) or set(env or {}) - GIVEN:
        return "only a git directory of synthesis's own takes variables, and only where its files and its commits are"
    if (line or apart) and (own or (sub == "ls-remote" and rest[:1] != ["--get-url"])) or set(apart or {}) - APART:
        return ("a judged line's variables are only those that name another repository, index or working tree, and neither they nor its "
                "options go to a git of synthesis's own or to the network call")
    at = 0
    while at < len(line):  # its -c pairs and the options that name another repository, each whole
        word = line[at]
        if word in ("-c", *SENDS) and at + 1 < len(line):
            at += 2
        elif word == "--bare" or word.partition("=")[0] in SENDS and "=" in word:
            at += 1
        else:
            return f"{word} is no option of a judged line's that the judging path passes on"
    if sub == "cat-file" and not (len(rest) == 1 and rest[0].partition("=")[0] == "--batch-check"):
        return "git cat-file runs here only as --batch-check, which names objects and reads no content through a program"
    if sub == "merge-base" and (words or len(rest) < 2):
        return "git merge-base runs here only on the commits it is given"
    if sub == "check-attr" and set(w for w in (rest[:rest.index("--")] if "--" in rest else rest) if w.startswith("-")) - {"--cached", "-a", "--all"}:
        return "git check-attr runs here only on the working tree's or the index's attributes"
    if own:
        from synthesis import paths
        if not paths.inside(os.path.realpath(own), os.path.realpath(paths.home())):
            return f"{own} is no git directory of synthesis's own"
    if sub == "config" and (not set(rest) & CONFIG_READS or set(rest) & CONFIG_WRITES):
        return "git config runs here only to read"
    if sub == "remote" and rest not in ([], ["-v"]) and rest[:1] != ["get-url"]:
        return "git remote runs here only to list remotes or read a URL"
    if sub == "symbolic-ref" and (set(rest) & {"-d", "--delete"} or len([w for w in rest if not w.startswith("-")]) != 1):
        return "git symbolic-ref runs here only to read one ref"
    if sub == "show" and (len(rest) != 1 or ":" not in rest[0] or rest[0].startswith("-")):
        return "git show runs here only as <rev>:<path>"
    if sub == "grep":
        before = rest[:rest.index("--")] if "--" in rest else rest
        named = [w for at, w in enumerate(before) if not w.startswith("-") and (at == 0 or before[at - 1] not in GREP_VALUES)]
        if any(w.startswith(GREP_SHUT) for w in words) or not ("--untracked" in rest or (named and "-e" in rest)):
            return "git grep runs here only with --untracked or a revision, and no pager, driver or other repository"
    if sub == "ls-remote" and rest[:1] == ["--get-url"]:  # the URL after its rewriting, printed with no connection (H9)
        if len(rest) > 2 or any(w.startswith("-") for w in rest[1:]):
            return "git ls-remote --get-url runs here only with the remote it names"
    elif sub == "ls-remote":
        named = [w for w in rest if not w.startswith("-")]
        if where != os.sep or set(words) - TAG_OPTIONS or not named or not named[0].startswith("https://") or any(
                not w.startswith("refs/") for w in named[1:]) or any(c.isspace() for c in named[0]):
            return "git ls-remote runs here only from the root folder, against an https URL"
    if sub == "status" and "--ignore-submodules=all" not in rest:
        return "git status runs here only with --ignore-submodules=all"
    if sub == "diff" and not {"--cached", "--no-ext-diff", "--no-textconv"} <= set(rest):
        return "git diff runs here only as diff --cached, with no external diff and no textconv"
    return ""


def environment(own: str = "", env: dict | None = None, network: bool = False, apart: dict | None = None) -> dict:
    """The variables a judging-path git runs with (above): the caller's, less git's own but KEPT and less SSH_ASKPASS;
    with `own`, that git directory and no other configuration; a judged line's `apart`, under QUIET; for the network
    call, https alone, or no protocol at all while OFFLINE."""
    found = {k: v for k, v in os.environ.items() if (not k.startswith("GIT_") or k in KEPT) and k != "SSH_ASKPASS"}
    for given in (NO_CONFIG if own or network else {}, env or {}, apart or {}, {"GIT_DIR": own} if own else {}, QUIET):
        found.update(given)
    if network and not OFFLINE:
        found["GIT_ALLOW_PROTOCOL"] = "https"
    return found


def run(where: str, *args: str, timeout: float = 20.0, text: bool = False, own: str = "", env: dict | None = None, given=None,
        line=(), apart: dict | None = None):
    """`git args` in the folder `where`, as the judging path runs git (above): the CompletedProcess, its output bytes, or
    text with `text`. `own` is a git directory of synthesis's own, `env` the variables that say where its files and
    commits are, `given` what git reads on stdin; `line` and `apart` are a judged line's own options and variables (H9).
    Raises Refused for a git it may not start, and what subprocess.run raises for one that does not finish."""
    import subprocess
    why = refused(args, where, own, env, tuple(line), apart)
    if why:
        raise Refused(why)
    network = args[0] == "ls-remote" and "--get-url" not in args
    command = ["git", *SWITCHES, *(ASKED if network else ()), *((*line, *SWITCHES) if line else ()), "-C", where, *args]
    how = {"input": given} if given is not None else {"stdin": subprocess.DEVNULL}
    return subprocess.run(command, capture_output=True, timeout=timeout, text=text, env=environment(own, env, network, apart), **how)
