"""No program a git configuration names runs while the guard judges a call (H1-F8, the guard git audit of 2026-12-02).

The guard runs git while it judges: the PR gate's tag check asks which version tags the gated repository holds, the
deploy date check reads dates at the published commit, the PR gate reads the branch a switch leaves current and the tags
a push carries along, and the session start snapshots the checkout's uncommitted work. Git starts the programs its
configuration names, and that configuration is an agent's to write. Each route here names a program that appends to a
marker file, and each entry point, driven as the hook drives it, leaves no marker. Each route's control, plain git with
the same configuration, writes the marker, so a route that stops being live on some git fails here instead of passing
unseen. The census and the source lint hold every git the judging path starts to one way of starting it
(synthesis/gitrun.py). Written before the fix: every test function fails on the code before it.
"""

import ast
import contextlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

from synthesis import checkout, gitrun, guards, hook

ROOT = Path(__file__).resolve().parents[1]
GATED = {"acme/widgets": {"since": "2026-01-01", "branch": "main"}}
HOOKS = ("pre-commit", "post-commit", "post-checkout", "post-merge", "pre-push", "reference-transaction", "post-index-change",
         "pre-auto-gc", "post-rewrite", "push-to-checkout", "fsmonitor-watchman")
SWITCHES = ["--no-replace-objects", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null"]


def _setup(root: Path, repo: Path, *args, check=True):
    """Setup git, which never starts a plant: its own global config, no hooks, no monitor."""
    env = {**os.environ, "HOME": str(root), "GIT_CONFIG_GLOBAL": str(root / "setup.gitconfig"), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", *args],
                          env=env, capture_output=True, text=True, check=check, timeout=60)


class _Unauthorized(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="probe"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_POST = do_GET

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def port():
    """A local server that answers every request 401, so git asks a credential helper or askpass."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Unauthorized)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    """A checkout of acme/widgets with a dated post, a catalog, a branch `side` and an annotated tag v1.0.0, level with
    its bare remote, which holds main and v1.0.0."""
    root = tmp_path_factory.mktemp("template")
    (root / "setup.gitconfig").write_text("[user]\n\temail = probe@example.com\n\tname = probe\n[init]\n\tdefaultBranch = main\n",
                                          encoding="utf-8")
    repo, bare = root / "repo", root / "acme" / "widgets.git"
    repo.mkdir()
    bare.mkdir(parents=True)
    _setup(root, bare, "init", "-q", "--bare", "-b", "main")
    _setup(root, repo, "init", "-q", "-b", "main")
    (repo / "a.txt").write_text("one\n", encoding="utf-8")
    (repo / "b.txt").write_text("bee\n", encoding="utf-8")
    (repo / "content" / "posts" / "p1").mkdir(parents=True)
    (repo / "content" / "posts" / "p1" / "index.md").write_text("---\ndate: 2020-01-02\n---\nhello\n", encoding="utf-8")
    _setup(root, repo, "add", "-A")
    _setup(root, repo, "commit", "-qm", "base")
    _setup(root, repo, "branch", "side")
    _setup(root, repo, "tag", "-a", "v1.0.0", "-m", "v1")
    _setup(root, repo, "remote", "add", "origin", str(bare))
    _setup(root, repo, "push", "-q", "origin", "main", "v1.0.0")
    _setup(root, repo, "fetch", "-q", "origin")
    _setup(root, repo, "remote", "set-head", "origin", "main")
    time.sleep(1.1)  # past git's racy-timestamp window, so a later stat check reads like an ordinary one
    return root


class World:
    """One test's copy of the template, with the programs a route plants, each appending to `marker`."""

    def __init__(self, root: Path, port: int):
        self.root, self.port = root, port
        self.repo, self.bare, self.marker, self.include = root / "repo", root / "acme" / "widgets.git", root / "marker", root / "inc.gitconfig"
        self.plant, self.fail = root / "plant.sh", root / "plant-fail.sh"
        self.filter, self.process, self.hooks = root / "filter.sh", root / "filter-process.sh", root / "hooks"
        for path, text in ((self.plant, "exit 0\n"), (self.fail, "exit 1\n"), (self.filter, "exec cat\n"), (self.process, "exit 1\n")):
            path.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$0 $*\" >> '{self.marker}'\n{text}", encoding="utf-8")
            path.chmod(0o755)
        self.hooks.mkdir()
        for name in HOOKS:
            (self.hooks / name).write_text(f"#!/bin/sh\nprintf '%s\\n' \"hook {name}\" >> '{self.marker}'\nexit 0\n", encoding="utf-8")
            (self.hooks / name).chmod(0o755)

    def git(self, *args, check=True):
        return _setup(self.root, self.repo, *args, check=check)

    def fired(self) -> str:
        """What the plants wrote since the last look; the marker is taken away."""
        text = self.marker.read_text(encoding="utf-8", errors="replace") if self.marker.exists() else ""
        if self.marker.exists():
            self.marker.unlink()
        return text

    def global_config(self, text: str) -> None:
        with open(os.environ["GIT_CONFIG_GLOBAL"], "a", encoding="utf-8") as handle:
            handle.write(text)

    def included(self, text: str) -> None:
        self.include.write_text(text, encoding="utf-8")
        self.git("config", "include.path", str(self.include))

    def appended(self, text: str) -> None:
        with open(self.repo / ".git" / "config", "a", encoding="utf-8") as handle:
            handle.write(text)

    def drop_objects(self, every: bool) -> None:
        """The loose objects of HEAD's files gone from the store, or every loose object, as in a partial clone."""
        listed = self.git("ls-tree", "-r", "HEAD").stdout.split("\n")
        wanted = None if every else {row.split()[2] for row in listed if row.strip()}
        for loose in sorted((self.repo / ".git" / "objects").glob("[0-9a-f][0-9a-f]/*")):
            if wanted is None or loose.parent.name + loose.name in wanted:
                loose.chmod(0o644)
                loose.unlink()


@pytest.fixture
def world(template, tmp_path, port):
    root = tmp_path / "w"
    shutil.copytree(template, root, symlinks=True)
    w = World(root, port)
    w.git("remote", "set-url", "origin", str(w.bare))
    w.git("update-index", "-q", "--refresh")
    return w


def _filter_driver(w: World, key: str = "clean") -> str:
    return f"[filter \"probe\"]\n\t{key} = {w.filter if key != 'process' else w.process}\n" + (
        f"\tsmudge = {w.filter}\n" if key == "clean" else "")


def _config_hook(w: World) -> str:
    return f"[hook \"probe\"]\n\tcommand = {w.plant} config-hook\n" + "".join(f"\tevent = {e}\n" for e in HOOKS)


def _promisor(w: World, url: str, every: bool) -> None:
    for key, value in (("core.repositoryformatversion", "1"), ("extensions.partialClone", "evil"), ("remote.evil.promisor", "true"),
                       ("protocol.ext.allow", "always"), ("remote.evil.url", url)):
        w.git("config", key, value)
    w.drop_objects(every)


def _http(w: World) -> None:
    w.git("remote", "set-url", "origin", f"http://127.0.0.1:{w.port}/acme/widgets.git")


PLANT = {  # route: how its program is named
    "fsmonitor-include": lambda w: w.included(f"[core]\n\tfsmonitor = {w.plant}\n"),
    "fsmonitor-append": lambda w: w.appended(f"[core]\n\tfsmonitor = {w.plant}\n"),
    "fsmonitor-global": lambda w: w.global_config(f"[core]\n\tfsmonitor = {w.plant}\n"),
    "fsmonitor-worktree-config": lambda w: (w.git("config", "core.repositoryformatversion", "1"), w.git("config", "extensions.worktreeConfig", "true"),
                                            (w.repo / ".git" / "config.worktree").write_text(f"[core]\n\tfsmonitor = {w.plant}\n", encoding="utf-8")),
    "fsmonitor-includeif": lambda w: (w.include.write_text(f"[core]\n\tfsmonitor = {w.plant}\n", encoding="utf-8"),
                                      w.git("config", f"includeIf.gitdir:{os.path.realpath(w.repo)}/.git.path", str(w.include))),
    "hookspath": lambda w: w.included(f"[core]\n\thooksPath = {w.hooks}\n"),
    "hooks-dotgit": lambda w: [shutil.copy2(w.hooks / name, w.repo / ".git" / "hooks" / name) for name in HOOKS],
    "hooks-config": lambda w: w.included(_config_hook(w)),
    "hooks-config-global": lambda w: w.global_config(_config_hook(w)),
    "filter": lambda w: ((w.repo / ".gitattributes").write_text("* filter=probe\n", encoding="utf-8"), w.included(_filter_driver(w))),
    "filter-info": lambda w: ((w.repo / ".git" / "info").mkdir(exist_ok=True),
                              (w.repo / ".git" / "info" / "attributes").write_text("* filter=probe\n", encoding="utf-8"), w.included(_filter_driver(w))),
    "filter-process": lambda w: ((w.repo / ".gitattributes").write_text("* filter=probe\n", encoding="utf-8"), w.included(_filter_driver(w, "process"))),
    "filter-global": lambda w: ((w.repo / ".gitattributes").write_text("* filter=probe\n", encoding="utf-8"), w.global_config(_filter_driver(w))),
    "ext": lambda w: (w.git("config", "protocol.ext.allow", "always"), w.git("remote", "set-url", "origin", f"ext::{w.fail} %S /acme/widgets")),
    "ext-insteadof": lambda w: (w.git("remote", "set-url", "origin", "https://example.invalid/acme/widgets.git"), w.included(
        f"[protocol \"ext\"]\n\tallow = always\n[url \"ext::{w.fail} %S \"]\n\tinsteadOf = https://example.invalid\n")),
    "uploadpack": lambda w: w.included(f"[remote \"origin\"]\n\tuploadpack = {w.fail}\n"),
    "gitproxy": lambda w: (w.git("remote", "set-url", "origin", "git://127.0.0.1:1/acme/widgets.git"), w.included(f"[core]\n\tgitProxy = {w.fail}\n")),
    "credential": lambda w: (_http(w), w.included(f"[credential]\n\thelper = {w.plant}\n")),
    "askpass": lambda w: (_http(w), w.included(f"[core]\n\taskPass = {w.plant}\n")),
    "ext-global": lambda w: (w.git("remote", "set-url", "origin", "https://example.invalid/acme/widgets.git"), w.global_config(
        f"[protocol \"ext\"]\n\tallow = always\n[url \"ext::{w.fail} %S \"]\n\tinsteadOf = https://example.invalid\n")),
    "uploadpack-global": lambda w: w.global_config(f"[remote \"origin\"]\n\tuploadpack = {w.fail}\n"),
    "credential-global": lambda w: (_http(w), w.global_config(f"[credential]\n\thelper = {w.plant}\n")),
    "partial-clone": lambda w: (_promisor(w, str(w.bare), False), w.included(f"[remote \"evil\"]\n\tuploadpack = {w.fail}\n")),
    "partial-clone-ext": lambda w: _promisor(w, f"ext::{w.fail} %S /acme/widgets", False),
    "partial-clone-objects": lambda w: _promisor(w, f"ext::{w.fail} %S /acme/widgets", True),
}


def _control(w: World, route: str) -> list:
    """A plain git command that reaches the route."""
    if route.startswith("fsmonitor"):
        return ["status", "--porcelain"]
    if route.startswith(("hookspath", "hooks-")):
        return ["update-ref", "refs/probe/control", "HEAD"]
    if route.startswith("filter"):
        (w.repo / "a.txt").write_text("changed by the control\n", encoding="utf-8")
        return ["add", "a.txt"]
    if route.startswith("partial-clone"):
        return ["cat-file", "-p", "HEAD:a.txt"]
    return ["ls-remote", "origin"]


def _config_hooks() -> bool:
    """Whether this git runs hooks its configuration names (`hook.<name>.command`, newer gits only)."""
    done = subprocess.run(["git", "-c", "hook.probe.command=true", "-c", "hook.probe.event=pre-commit", "hook", "list", "pre-commit"],
                          capture_output=True, text=True)
    return done.returncode == 0 and "probe" in done.stdout


def _plant(w: World, route: str) -> None:
    PLANT[route](w)
    assert w.fired() == "", f"setting up {route} started its program"


def _live(w: World, route: str) -> None:
    """The route's control: plain git, with the same configuration, starts the program."""
    subprocess.run(["git", "-C", str(w.repo), *_control(w, route)], capture_output=True, text=True, timeout=60,
                   env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, stdin=subprocess.DEVNULL)
    if not w.fired():
        if route.startswith("hooks-config") and not _config_hooks():
            pytest.skip("this git runs no hook its configuration names")
        pytest.fail(f"the control for {route} started nothing, so the route is not live on this git")


def _pre_tool_use(w: World, command: str, write_config, config: dict) -> str:
    """The hook's PreToolUse on a shell command in the checkout: the reason it holds the call, '' for none."""
    write_config(config)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        hook.pre_tool_use({"session_id": "S-probe", "cwd": str(w.repo), "hook_event_name": "PreToolUse", "tool_name": "Bash",
                           "tool_input": {"command": command}})
    said = out.getvalue().strip()
    return json.loads(said)["hookSpecificOutput"]["permissionDecisionReason"] if said else ""


def _session_start(w: World) -> None:
    with contextlib.redirect_stdout(io.StringIO()):
        hook.session_start({"session_id": "S-probe", "cwd": str(w.repo), "hook_event_name": "SessionStart", "source": "compact"})


def _changed(w: World) -> None:
    """A tracked change in the working tree and a staged one, so a snapshot writes through an index of its own."""
    (w.repo / "a.txt").write_text("one\ntwo\n", encoding="utf-8")
    (w.repo / "b.txt").write_text("bee\nsting\n", encoding="utf-8")
    w.git("add", "b.txt")


# --- the four entry points the audit found exposed --------------------------------------------------------------------

TAG_ROUTES = ["ext", "ext-insteadof", "uploadpack", "gitproxy", "credential", "askpass", "ext-global", "uploadpack-global", "credential-global"]


@pytest.mark.parametrize("route", TAG_ROUTES)
def test_the_tag_check_starts_no_program_a_configuration_names(world, write_config, route):
    """The PR gate's tag check asks the gated repository on GitHub from the root folder, with no configuration of the
    checkout's or the user's: none of their transports, helpers or askpass. GitHub cannot be reached from the tests, so
    the version-tag push waits, as a push to a remote that cannot be asked waits."""
    _plant(world, route)
    said = _pre_tool_use(world, "git push origin refs/tags/v1.0.0", write_config, {"pr_gated": GATED})
    assert world.fired() == "", f"the tag check started a program by {route}"
    assert "version tag" in said and "acme/widgets" in said, said
    _live(world, route)


@pytest.mark.parametrize("line, route", [(line, route) for line in ("git push --follow-tags origin side", "followTags: git push origin side")
                                         for route in ("ext", "partial-clone-objects")])
def test_a_push_that_carries_tags_along_starts_no_program(world, write_config, line, route):
    """The tags a --follow-tags push (or push.followTags) carries are read with no lazy fetch, and the gated repository is
    asked as the tag check asks it."""
    if line.startswith("followTags: "):
        world.git("config", "push.followTags", "true")
        line = line.split(": ", 1)[1]
    _plant(world, route)
    _pre_tool_use(world, line, write_config, {"pr_gated": GATED})
    assert world.fired() == "", f"`{line}` started a program by {route}"
    _live(world, route)


@pytest.mark.parametrize("route", ["partial-clone", "partial-clone-ext", "partial-clone-objects"])
def test_the_deploy_date_check_starts_no_program(world, write_config, route):
    """The deploy date check reads the published commit's dates with no lazy fetch through a promisor remote."""
    _plant(world, route)
    said = _pre_tool_use(world, "npx wrangler pages deploy dist", write_config, {})
    assert world.fired() == "", f"the deploy date check started a program by {route}"
    assert said, "a deploy waits for the principal's code, or for dates the guard can read"
    _live(world, route)


def test_a_switch_the_pr_gate_reads_starts_no_program(world, write_config):
    """`_switched_to` reads the branch a switch leaves current with no lazy fetch."""
    _plant(world, "partial-clone-objects")
    _pre_tool_use(world, "git checkout side", write_config, {"pr_gated": GATED})
    assert world.fired() == "", "the PR gate's read of a switch started a program"
    _live(world, "partial-clone-objects")


START_ROUTES = ["fsmonitor-include", "fsmonitor-append", "fsmonitor-global", "fsmonitor-worktree-config", "fsmonitor-includeif",
                "hookspath", "hooks-dotgit", "hooks-config", "hooks-config-global", "filter", "filter-info", "filter-process",
                "filter-global", "partial-clone", "partial-clone-ext", "partial-clone-objects"]


@pytest.mark.parametrize("route", START_ROUTES)
@pytest.mark.parametrize("changed", [True, False], ids=["changed", "unchanged"])
def test_the_session_start_snapshot_starts_no_program(world, route, changed):
    """The session start's snapshot reads the checkout through a git directory of synthesis's own: none of the
    checkout's or the user's configuration, attributes file, hooks or promisor is read. A checkout whose objects are
    gone gives no snapshot and asks no remote; any other keeps its change, read back byte for byte."""
    if changed:
        _changed(world)
    else:
        os.utime(world.repo / "a.txt")  # a file git must read again to know it unchanged
    _plant(world, route)
    _session_start(world)
    assert world.fired() == "", f"the session-start snapshot started a program by {route}"
    rows = [r for r in checkout.journal() if r.get("sha")]
    if changed and route != "partial-clone-objects":
        assert rows and checkout.show(rows[0]["sha"], str(world.repo / "a.txt")) == b"one\ntwo\n"
    else:
        assert rows == []
    _live(world, route)


@pytest.mark.parametrize("route", ["fsmonitor-include", "filter", "hooks-config", "partial-clone-ext"])
def test_a_claims_snapshot_starts_no_program_either(world, route):
    """A claim's, a release's and a commit's snapshot (untracked files kept too) are taken the same way."""
    _changed(world)
    (world.repo / "new.md").write_text("an untracked record\n", encoding="utf-8")
    _plant(world, route)
    sha = checkout.snapshot(str(world.repo), "claim", "S-probe")
    assert world.fired() == "", f"a claim's snapshot started a program by {route}"
    assert checkout.show(sha, str(world.repo / "new.md")) == b"an untracked record\n"
    _live(world, route)


def test_a_snapshot_keeps_its_commit_and_ref_out_of_the_checkout_and_reads_back_byte_for_byte(world):
    """The snapshot's objects and its journal ref are written in a store of synthesis's own, which borrows the checkout's
    objects: the checkout's refs, objects, index and stash are as they were, and each kept file reads back byte for byte,
    the index's own state among them."""
    _changed(world)
    (world.repo / "scan.bin").write_bytes(b"%PDF\x00\xff\r\n")
    objects = sorted(p.name for p in (world.repo / ".git" / "objects").rglob("*") if p.is_file())
    index = (world.repo / ".git" / "index").read_bytes()
    sha = checkout.snapshot(str(world.repo), "claim", "S-probe")
    assert sha and world.git("for-each-ref", "refs/synthesis/").stdout == ""
    assert sorted(p.name for p in (world.repo / ".git" / "objects").rglob("*") if p.is_file()) == objects
    assert (world.repo / ".git" / "index").read_bytes() == index and world.git("stash", "list").stdout == ""
    assert world.git("cat-file", "-e", sha, check=False).returncode != 0  # the commit is not in the checkout's store
    assert checkout.show(sha, str(world.repo / "a.txt")) == b"one\ntwo\n"
    assert checkout.show(sha, str(world.repo / "scan.bin")) == b"%PDF\x00\xff\r\n"
    assert checkout.show(sha + "^2", str(world.repo / "b.txt")) == b"bee\nsting\n"  # what the index held


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes a folder whatever its mode")
def test_a_snapshot_is_kept_in_the_state_and_in_the_board_only_by_a_command_that_may_not_write_there(world, monkeypatch):
    """The hook, and a command run outside a sandbox, keep their snapshots where no agent's shell writes (the state), since
    git reads settings in the folder a look is made in. An agent's own claim, release or commit inside its sandbox, which
    keeps the state from it, uses the board. Each reads back."""
    from synthesis import approvals, paths
    _changed(world)
    hooks = checkout.snapshot(str(world.repo), "session start", "S-probe", untracked=False)  # in the hook, as the conftest says
    assert list((paths.state() / "journal").glob(f"*/*/refs/synthesis/journal/*-{hooks[:10]}"))
    monkeypatch.setattr(approvals, "IN_HOOK", False)
    (world.repo / "a.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")
    commands = checkout.snapshot(str(world.repo), "claim", "S-probe")
    assert list((paths.state() / "journal").glob(f"*/*/refs/synthesis/journal/*-{commands[:10]}")) and not (paths.board() / "journal").exists()
    (world.repo / "a.txt").write_text("four\n", encoding="utf-8")
    (paths.state() / "journal").chmod(0o500)  # what a sandbox does
    try:
        inside = checkout.snapshot(str(world.repo), "claim", "S-probe")
    finally:
        (paths.state() / "journal").chmod(0o700)
    assert list((paths.board() / "journal").glob(f"*/*/refs/synthesis/journal/*-{inside[:10]}"))
    assert checkout.show(hooks, str(world.repo / "a.txt")) == b"one\ntwo\n"
    assert checkout.show(commands, str(world.repo / "a.txt")) == b"one\ntwo\nthree\n"
    assert checkout.show(inside, str(world.repo / "a.txt")) == b"four\n"


def test_the_refs_earlier_releases_kept_in_the_checkout_go_once_old_by_a_commands_own_git(world, monkeypatch):
    """Snapshots earlier releases kept under the checkout's own refs/synthesis/journal/ go once KEEP_DAYS old, as those
    releases removed them, at a command's own snapshot; the hook never writes the checkout, so it leaves them be."""
    from synthesis import approvals
    head = world.git("rev-parse", "HEAD").stdout.strip()
    old, new = "refs/synthesis/journal/20200101T000000-" + head[:10], time.strftime("refs/synthesis/journal/%Y%m%dT%H%M%S-") + head[:10]
    for ref in (old, new):
        world.git("update-ref", ref, head)
    _changed(world)
    checkout.snapshot(str(world.repo), "session start", "S-probe", untracked=False)
    assert world.git("for-each-ref", "--format=%(refname)", "refs/synthesis/").stdout.split() == sorted([old, new])
    monkeypatch.setattr(approvals, "IN_HOOK", False)
    checkout.snapshot(str(world.repo), "claim", "S-probe")
    assert world.git("for-each-ref", "--format=%(refname)", "refs/synthesis/").stdout.split() == [new]


def test_a_store_is_begun_anew_each_turn_and_one_twice_as_old_goes(world):
    """A checkout's store is begun anew once the newest is KEEP_DAYS old, and one more than twice that old goes, as does
    what a stopped look left: every snapshot is kept KEEP_DAYS at least, and the stores do not grow without end."""
    from synthesis import paths

    def day(days_ago: float) -> str:
        return time.strftime("%Y%m%d", time.localtime(time.time() - days_ago * 86400))
    _changed(world)
    first = checkout.snapshot(str(world.repo), "claim", "S-probe")
    begun = next((paths.state() / "journal").glob("*/[0-9]*[0-9]"))
    root, older, oldest = begun.parent, day(checkout.KEEP_DAYS + 1), day(2 * checkout.KEEP_DAYS + 2)
    begun.rename(root / older)
    (root / oldest).mkdir()
    stale = paths.state() / "journal" / ".look-stale"
    stale.mkdir()
    os.utime(stale, (time.time() - 2 * 86400,) * 2)
    (world.repo / "a.txt").write_text("again\n", encoding="utf-8")
    second = checkout.snapshot(str(world.repo), "claim", "S-probe")
    assert sorted(p.name for p in root.iterdir()) == [older, day(0)] and not stale.exists()
    assert checkout.show(first, str(world.repo / "a.txt")) == b"one\ntwo\n"
    assert checkout.show(second, str(world.repo / "a.txt")) == b"again\n"


def test_a_change_git_tells_only_by_reading_the_file_is_seen_as_the_checkouts_own_git_sees_it(world):
    """git trusts an entry's stat alone only where the index is newer than the file; a look keeps the index's own times
    and the checkout's stat settings, so a change of the same size at the same time is read, as the checkout's git reads
    it (found under load: a copy with a time of its own let a session's handoff pass over a file it had just written)."""
    world.git("config", "core.trustctime", "false")
    tracked, index = world.repo / "a.txt", world.repo / ".git" / "index"
    was = tracked.stat()
    os.utime(index, ns=(was.st_atime_ns, was.st_mtime_ns))  # the index no newer than the file
    tracked.write_text("ONE\n", encoding="utf-8")  # the same size as what the index holds
    os.utime(tracked, ns=(was.st_atime_ns, was.st_mtime_ns))
    assert subprocess.run(["git", "-C", str(world.repo), "status", "--porcelain"], capture_output=True, text=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout == " M a.txt\n"
    assert checkout._changes(str(world.repo), False) == [" M a.txt"]


def test_a_snapshot_keeps_out_what_the_checkout_and_the_user_ignore(world):
    """The look of its own keeps the ignore patterns the checkout's own exclude file and the user's excludes file hold,
    so a claim's snapshot keeps no file the agent's own git would not list."""
    ignored = world.root / "global-ignore"
    ignored.write_text("*.log\n", encoding="utf-8")
    world.global_config(f"[core]\n\texcludesFile = {ignored}\n")
    (world.repo / ".git" / "info" / "exclude").write_text("*.tmp\n", encoding="utf-8")
    for name in ("kept.md", "noise.log", "scratch.tmp"):
        (world.repo / name).write_text(name + "\n", encoding="utf-8")
    sha = checkout.snapshot(str(world.repo), "claim", "S-probe")
    assert checkout.journal()[0]["files"] == ["kept.md"] and checkout.show(sha, str(world.repo / "kept.md")) == b"kept.md\n"


@pytest.mark.parametrize("event, route", [("session-start", "fsmonitor-include"), ("session-start", "hooks-config"),
                                          ("pre-tool-use", "partial-clone-ext")])
def test_the_installed_hook_starts_no_program_a_configuration_names(world, write_config, isolated_home, event, route):
    """The same through the hook as a harness runs it: the installed launcher, which starts its pinned interpreter
    isolated, with only the variables it keeps and the real git first on PATH (the audit's end-to-end runs)."""
    from synthesis import install
    if not install.pinned_python():
        pytest.skip("no interpreter owned by root on this machine to pin")
    install.install(ROOT)
    _changed(world)
    _plant(world, route)
    write_config({})
    payload = {"session_id": "S-probe", "cwd": str(world.repo), **({"source": "compact"} if event == "session-start" else {
        "tool_name": "Bash", "tool_input": {"command": "npx wrangler pages deploy dist"}})}
    done = subprocess.run([str(isolated_home / "bin" / "synthesis-hook"), event], input=json.dumps(payload), capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert world.fired() == "", f"the installed hook's {event} started a program by {route}"
    if event == "pre-tool-use":
        assert json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    else:
        assert checkout.show(checkout.journal()[0]["sha"], str(world.repo / "a.txt")) == b"one\ntwo\n"
    _live(world, route)


# --- the one way git starts on the judging path ---------------------------------------------------------------------------

def test_the_one_way_refuses_a_git_that_may_start_a_program(tmp_path):
    """F1: a subcommand that may run a hook, a filter or a monitor, or read the work tree through one, is never started;
    neither is a reading subcommand in a form that writes, pages or reaches past its folder."""
    from synthesis import gitrun, paths
    where = str(tmp_path)
    for args in (["status"], ["diff"], ["diff", "--cached"], ["cat-file", "--batch"], ["cat-file", "-p", ":a.txt"],
                 ["update-index", "--refresh"], ["grep", "-e", "x"], ["grep", "-e", "x", "--cached", "HEAD"],
                 ["grep", "-O", "-e", "x", "HEAD"], ["grep", "--textconv", "-e", "x", "HEAD"], ["grep", "--recurse-submodules", "-e", "x", "HEAD"],
                 ["show", "HEAD"], ["show", "--textconv", "HEAD:a.txt"], ["config", "core.fsmonitor", "x"], ["config", "--add", "a.b", "c"],
                 ["config", "--get", "a.b", "--unset"], ["symbolic-ref", "HEAD", "refs/heads/x"], ["symbolic-ref", "-d", "HEAD"],
                 ["remote", "add", "x", "y"], ["remote", "set-url", "origin", "y"], ["ls-remote", "origin"], ["fetch"], ["checkout", "side"],
                 ["log"], ["read-tree", "HEAD"], ["write-tree"], ["update-ref", "refs/x", "HEAD"], []):
        with pytest.raises(gitrun.Refused):
            gitrun.run(where, *args)
    for folder, args in ((where, ["ls-remote", "https://github.com/acme/widgets.git"]),  # from a folder a configuration can be in
                         (os.sep, ["ls-remote", "http://github.com/acme/widgets.git"]), (os.sep, ["ls-remote", "ext::sh -c x"]),
                         (os.sep, ["ls-remote", "--upload-pack=x", "https://github.com/acme/widgets.git"])):
        with pytest.raises(gitrun.Refused):
            gitrun.run(folder, *args)
    with pytest.raises(gitrun.Refused):  # a git directory of synthesis's own is in the synthesis home
        gitrun.run(where, "status", "--ignore-submodules=all", own=where)
    own = str(paths.home() / "probe.git")
    with pytest.raises(gitrun.Refused):
        gitrun.run(where, "status", own=own)  # its status never reads a submodule's own configuration
    with pytest.raises(gitrun.Refused):
        gitrun.run(where, "rev-parse", "HEAD", env={"GIT_DIR": where})  # no variables but where a git directory of its own writes
    with pytest.raises(gitrun.Refused):
        gitrun.run(where, "status", "--ignore-submodules=all", own=own, env={"GIT_CONFIG_GLOBAL": where})


def test_the_one_way_reads_git_object_metadata(template):
    repo = template / "repo"
    object_id = _setup(template, repo, "rev-parse", "HEAD:a.txt").stdout.strip()
    result = gitrun.run(str(repo), "cat-file", "--batch-check", given="HEAD:a.txt\n", text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"{object_id} blob 4\n"


def test_the_one_way_reads_with_the_switches_and_an_environment_of_its_own(tmp_path, monkeypatch):
    """F1's command and environment: the switches on git's own line, git's inherited variables gone but the two that say
    which configuration files the agent's git reads, no askpass, no lazy fetch, no transport, no prompt, no optional
    lock, stdin closed. The user's and the checkout's configuration are still read, so the PR gate reads what git will."""
    from synthesis import gitrun
    seen = {}

    def fake(argv, **kw):
        seen.update(argv=argv, **kw)
        return subprocess.CompletedProcess(argv, 0, "", "")
    for key, value in (("GIT_DIR", "/elsewhere"), ("GIT_CONFIG_COUNT", "1"), ("GIT_CONFIG_KEY_0", "core.fsmonitor"), ("GIT_ASKPASS", "/x"),
                       ("SSH_ASKPASS", "/y"), ("GIT_EXEC_PATH", "/z"), ("GIT_ALLOW_PROTOCOL", "ext:file"), ("GIT_TRACE2_EVENT", "/t")):
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(subprocess, "run", fake)
    gitrun.run(str(tmp_path), "config", "--get", "alias.ship")
    assert seen["argv"] == ["git", *SWITCHES, "-C", str(tmp_path), "config", "--get", "alias.ship"]
    env = seen["env"]
    assert {k for k in env if k.startswith("GIT_")} == {"GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GIT_NO_LAZY_FETCH", "GIT_ALLOW_PROTOCOL",
                                                       "GIT_TERMINAL_PROMPT", "GIT_OPTIONAL_LOCKS"} | set(gitrun.TRACES)
    assert len(gitrun.TRACES) == 13 and {env[t] for t in gitrun.TRACES} == {"0"}  # every trace off, the caller's target too (H9, S1)
    assert (env["GIT_CONFIG_GLOBAL"], env["GIT_NO_LAZY_FETCH"], env["GIT_ALLOW_PROTOCOL"], env["GIT_TERMINAL_PROMPT"],
            env["GIT_OPTIONAL_LOCKS"]) == (os.environ["GIT_CONFIG_GLOBAL"], "1", "", "0", "0")
    assert "SSH_ASKPASS" not in env and seen["stdin"] == subprocess.DEVNULL


def test_the_tag_check_asks_the_gated_repository_on_github_from_the_root_folder(monkeypatch):
    """F2: one https call to the gated repository's own URL, from `/`, with no configuration file at all, no credential
    helper and no askpass, so nothing of the checkout's or the user's reaches it; its answer is the tags. The shipped
    URL is GitHub's (the tests' own conftest points it at a closed port)."""
    seen = {}

    def fake(argv, **kw):
        seen.update(argv=argv, **kw)
        return subprocess.CompletedProcess(argv, 0, "abc\trefs/tags/v1.0.0\ndef\trefs/tags/v1.1.0\n", "")
    monkeypatch.setattr(guards, "TAGS_ASKED", "https://github.com/{}.git")
    assert re.search(r'^TAGS_ASKED = "https://github\.com/\{\}\.git"', (ROOT / "synthesis" / "guards.py").read_text(encoding="utf-8"), re.M)
    monkeypatch.setenv("GIT_DIR", "/elsewhere")
    monkeypatch.setenv("SSH_ASKPASS", "/y")
    monkeypatch.setattr(subprocess, "run", fake)
    assert guards._remote_tags("acme/widgets") == {"refs/tags/v1.0.0": "abc", "refs/tags/v1.1.0": "def"}
    assert seen["argv"] == ["git", *SWITCHES, "-c", "credential.helper=", "-c", "core.askPass=", "-C", "/", "ls-remote", "--tags",
                            "--refs", "https://github.com/acme/widgets.git", "refs/tags/v*"]
    env = seen["env"]
    assert (env["GIT_ALLOW_PROTOCOL"], env["GIT_CONFIG_GLOBAL"], env["GIT_CONFIG_NOSYSTEM"], env["GIT_NO_LAZY_FETCH"],
            env["GIT_TERMINAL_PROMPT"]) == ("https", os.devnull, "1", "1", "0")
    assert "GIT_DIR" not in env and "SSH_ASKPASS" not in env and seen["stdin"] == subprocess.DEVNULL and seen["timeout"] == 5


def test_a_caller_that_allows_no_protocol_keeps_the_tag_check_offline(monkeypatch):
    """The machine review classes a push offline: the tag check then reaches no repository, GitHub's included, and the
    push it could settle only by asking is held. Outside the review it asks over https again."""
    from synthesis import review
    seen = {}
    monkeypatch.setattr(subprocess, "run", lambda argv, **kw: seen.update(kw) or subprocess.CompletedProcess(argv, 128, "", "refused"))
    with review._offline():
        assert guards._remote_tags("acme/widgets") is None
    assert seen["env"]["GIT_ALLOW_PROTOCOL"] == ""
    guards._remote_tags("acme/widgets")
    assert seen["env"]["GIT_ALLOW_PROTOCOL"] == "https"


def _served(monkeypatch, answer) -> list:
    """GitHub's answer to the tag check's https call, mocked: (exit code, ls-remote's output). Every other git runs, and
    the calls answered are listed."""
    real, asked = subprocess.run, []

    def run(argv, **kw):
        if "ls-remote" in argv and any(str(a).startswith("https://") for a in argv):
            asked.append(argv[argv.index("-C") + 1:])
            return subprocess.CompletedProcess(argv, answer[0], answer[1], "")
        return real(argv, **kw)
    monkeypatch.setattr(subprocess, "run", run)
    return asked


def test_the_tag_check_passes_a_tag_github_holds_at_that_object_and_holds_one_it_lacks(world, write_config, monkeypatch):
    """The tag check still decides by the tags GitHub's copy of the gated repository holds: a push of a tag it holds at
    the same object goes through, a tag it lacks waits. The checkout's own remote is not what is asked."""
    tag = world.git("rev-parse", "refs/tags/v1.0.0").stdout.strip()
    world.git("tag", "-a", "v2.0.0", "-m", "v2")
    world.git("remote", "set-url", "origin", "https://example.invalid/acme/widgets.git")
    asked = _served(monkeypatch, (0, f"{tag}\trefs/tags/v1.0.0\n"))
    assert _pre_tool_use(world, "git push origin refs/tags/v1.0.0", write_config, {"pr_gated": GATED}) == ""
    said = _pre_tool_use(world, "git push origin refs/tags/v2.0.0", write_config, {"pr_gated": GATED})
    assert "version tag" in said and "v2.0.0" in said, said
    assert asked and all(a == ["/", "ls-remote", "--tags", "--refs", guards.TAGS_ASKED.format("acme/widgets"), "refs/tags/v*"] for a in asked)


def test_a_gated_repository_github_will_not_answer_anonymously_holds_its_version_tag_push(world, write_config, monkeypatch):
    """A private gated repository cannot be asked anonymously, so a version-tag push to it waits for the principal's
    code, even where the checkout's own remote already holds that tag at that object."""
    asked = _served(monkeypatch, (128, ""))
    said = _pre_tool_use(world, "git push origin refs/tags/v1.0.0", write_config, {"pr_gated": GATED})
    assert "version tag" in said and "acme/widgets" in said and len(asked) == 1, said


# --- every process the judging path starts, and every place in its modules that could start git ----------------------

def _turn(w: World, line: str) -> Path:
    """A Claude Code record of one turn that ran `line`, for the Stop hook."""
    now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
    rows = [{"type": "user", "timestamp": now, "message": {"role": "user", "content": "comment on the pull request"}},
            {"type": "assistant", "timestamp": now, "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": "toolu_probe1", "name": "Bash", "input": {"command": line}}]}},
            {"type": "user", "timestamp": now, "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "toolu_probe1", "content": "commented"}]}}]
    record = w.root / "records" / "S-probe.jsonl"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return record


def test_every_git_the_judging_path_starts_runs_the_one_way(world, write_config, monkeypatch):
    """The census: each judging entry point, as the hook drives it, starts git only with the switches on its line and
    the environment of its own, a monitor the caller's environment names included, and starts no other program."""
    world.git("config", "push.followTags", "true")
    _changed(world)
    started, real = [], subprocess.Popen

    class Recording(real):
        def __init__(self, args, *rest, **kw):
            started.append((list(args) if not isinstance(args, str) else [args], kw.get("env"), kw.get("stdin"), kw.get("cwd")))
            super().__init__(args, *rest, **kw)
    monkeypatch.setattr(subprocess, "Popen", Recording)
    for key, value in (("GIT_CONFIG_COUNT", "1"), ("GIT_CONFIG_KEY_0", "core.fsmonitor"), ("GIT_CONFIG_VALUE_0", str(world.plant)),
                       ("GIT_ASKPASS", str(world.plant)), ("SSH_ASKPASS", str(world.plant))):
        monkeypatch.setenv(key, value)
    for line, config in (("git push origin refs/tags/v1.0.0", {"pr_gated": GATED}), ("git push origin side", {"pr_gated": GATED}),
                         ("git checkout side", {"pr_gated": GATED}), ("npx wrangler pages deploy dist", {}),
                         ("gh pr comment 1 --body hi", {}), ('cd "$(git rev-parse --show-toplevel)" && ls', {})):
        _pre_tool_use(world, line, write_config, config)
    _session_start(world)
    guards.release_checkout(str(world.repo))
    write_config({"reply_watch": {}})
    record = _turn(world, 'cd "$(git rev-parse --show-toplevel)" && gh pr comment 1 --body hi')
    with contextlib.redirect_stdout(io.StringIO()):
        hook.stop({"session_id": "S-probe", "cwd": str(world.repo), "hook_event_name": "Stop", "stop_hook_active": False,
                   "transcript_path": str(record), "last_assistant_message": "I commented on the pull request."})
    assert world.fired() == ""
    gits = [s for s in started if os.path.basename(s[0][0]) == "git"]
    assert gits and [s[0] for s in started if s not in gits] == []
    allowed = {"GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GIT_NO_LAZY_FETCH", "GIT_ALLOW_PROTOCOL", "GIT_TERMINAL_PROMPT", "GIT_OPTIONAL_LOCKS",
               "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"} | {
        f"GIT_{who}_{what}" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL", "DATE")} | set(gitrun.TRACES)  # a snapshot's commit
    for argv, env, stdin, cwd in gits:
        sub = argv[argv.index("-C") + 2] if "-C" in argv else ""
        network = sub == "ls-remote" and "--get-url" not in argv  # --get-url prints a URL and exits: no connection (H9)
        assert argv[1:6] == SWITCHES and env is not None and stdin in (subprocess.DEVNULL, subprocess.PIPE), argv
        between = argv[6:argv.index("-C")]  # nothing, the network call's pair, or a line's own options with the switches again (H9)
        assert between in ([], list(gitrun.ASKED)) or between[-5:] == SWITCHES, argv
        assert {k for k in env if k.startswith("GIT_")} <= allowed and "SSH_ASKPASS" not in env, (argv, sorted(env))
        assert (env["GIT_NO_LAZY_FETCH"], env["GIT_TERMINAL_PROMPT"], env["GIT_OPTIONAL_LOCKS"]) == ("1", "0", "0"), argv
        assert {env.get(t) for t in gitrun.TRACES} == {"0"}, argv  # every trace off (H9, S1)
        assert env["GIT_ALLOW_PROTOCOL"] == ("https" if network else ""), argv
        if network or "GIT_DIR" in env:  # the network call and a git directory of synthesis's own read no configuration
            assert (env["GIT_CONFIG_GLOBAL"], env["GIT_CONFIG_NOSYSTEM"]) == (os.devnull, "1"), argv
        if "GIT_DIR" in env:
            assert env["GIT_DIR"].startswith(os.path.realpath(os.environ["SYNTHESIS_HOME"])) or env["GIT_DIR"].startswith(
                os.environ["SYNTHESIS_HOME"]), env["GIT_DIR"]


JUDGING = ("hook", "guards", "paths", "sends", "checkout", "approvals", "board", "project", "reply_check", "autopilot", "rituals",
           "install", "judge", "update")
NOT_JUDGING = {  # (module, function): why its git is a command's own, never the judging path's
    ("checkout", "_plain"): "`synthesis index set` and a command's own snapshot, in the agent's own process: never in the hook",
    ("project", "_git"): "`synthesis resume` and `synthesis handoff`, the agent's own commands",
    ("install", "_spend_release"): "the release tool's fresh clone in the protected releases folder, with no configuration but the clone's",
    ("install", "_git_global"): "install's and uninstall's record of the global hooks path, read and written by the installer",
}


STARTERS = frozenset({"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput", "system", "popen",
                      "execv", "execve", "execvp", "execvpe", "execl", "execle", "execlp", "execlpe", "spawnv", "spawnve", "spawnvp",
                      "spawnvpe", "posix_spawn", "posix_spawnp", "create_subprocess_exec", "create_subprocess_shell"})


def _git_words(node) -> bool:
    """A list or tuple whose first word is git, or a command line or program that is git."""
    if isinstance(node, (ast.List, ast.Tuple)) and node.elts:
        node = node.elts[0]
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.split(" ")[0] == "git"


def _starts_git(top) -> bool:
    """Whether a function (or class, or statement) starts git: a call that starts a program, handed git's words outright
    or through a name the same function sets to them. A word list handed to the guard's own readers starts nothing."""
    held = {t.id for n in ast.walk(top) if isinstance(n, ast.Assign) and _git_words(n.value) for t in n.targets if isinstance(t, ast.Name)}
    for call in (n for n in ast.walk(top) if isinstance(n, ast.Call) and n.args):
        name = getattr(call.func, "attr", getattr(call.func, "id", ""))
        first = call.args[0]
        if name in STARTERS and (_git_words(first) or (isinstance(first, ast.Name) and first.id in held)):
            return True
    return False


def test_no_module_on_the_judging_path_starts_git_but_through_the_one_way():
    """The source lint: in every module the judging path imports, git starts only in synthesis/gitrun.py, or in a function
    named here as no part of the judging path, each with why; every name here still starts git, so the list stays true."""
    found = set()
    for module in JUDGING:
        tree = ast.parse((ROOT / "synthesis" / f"{module}.py").read_text(encoding="utf-8"))
        found |= {(module, getattr(top, "name", "(module)")) for top in tree.body if _starts_git(top)}
    assert found - set(NOT_JUDGING) == set(), sorted(found - set(NOT_JUDGING))
    assert set(NOT_JUDGING) <= found, sorted(set(NOT_JUDGING) - found)
    runner = ast.parse((ROOT / "synthesis" / "gitrun.py").read_text(encoding="utf-8"))
    assert [top.name for top in runner.body if _starts_git(top)] == ["run"]


@pytest.mark.skipif(os.environ.get("SYNTHESIS_TEST_NETWORK") != "1", reason="asks GitHub; set SYNTHESIS_TEST_NETWORK=1 to run it")
def test_the_tag_check_reads_github_anonymously_and_runs_no_helper_the_user_names(monkeypatch, tmp_path):
    """The real call: a public repository answers with its version tags; one GitHub will not answer anonymously (a
    private or missing repository) gives None, with a credential helper and an askpass in the user's global config
    left unstarted."""
    marker, helper = tmp_path / "marker", tmp_path / "helper.sh"
    helper.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$0 $*\" >> '{marker}'\nexit 0\n", encoding="utf-8")
    helper.chmod(0o755)
    with open(os.environ["GIT_CONFIG_GLOBAL"], "a", encoding="utf-8") as handle:
        handle.write(f"[credential]\n\thelper = {helper}\n[core]\n\taskPass = {helper}\n")
    monkeypatch.setattr(guards, "TAGS_ASKED", "https://github.com/{}.git")
    tags = guards._remote_tags("synthesisengineering/synthesis-skills")
    assert tags and "refs/tags/v5.0.0" in tags
    assert guards._remote_tags("synthesisengineering/no-such-repository-h1-f8") is None
    assert not marker.exists()
