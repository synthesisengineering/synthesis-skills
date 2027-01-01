"""Sessions that share one checkout publish and land without touching each other's work (R15).

2026-12-01: several sessions with disjoint claims shared one checkout of a records repository. The checkout's main and
the remote's main had both moved on. One session's tracked edits and untracked files, one of them at a path the remote
now tracked with other bytes, blocked another session's merge and push: `synthesis handoff` stopped at the divergence
and left the integration to be done by hand, in a checkout that held every session's work, and nothing kept each
session's work apart. Every repository here is a synthetic one in the test's own folder.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from synthesis import board, checkout, cli, integrate, paths, project, worktree

SEED = {
    "projects/alpha/CONTEXT.md": "# alpha\nstate: started\n",
    "projects/alpha/REFERENCE.md": "# alpha reference\n",
    "projects/beta/CONTEXT.md": "# beta\nstate: started\n",
    "projects/index.yaml": "- id: alpha\n  status: active\n- id: beta\n  status: active\n",
}
A_WORK = {"projects/alpha/CONTEXT.md": "# alpha\nstate: finished by A\n", "projects/alpha/decisions.md": "A decided\n"}
B_WIP = {"projects/beta/CONTEXT.md": "# beta\nstate: B is half way\n", "projects/beta/notes.md": "B's own notes\n",
         "projects/beta/staged.md": "staged by B\n"}
UPSTREAM = {"projects/beta/CONTEXT.md": "# beta\nstate: changed on another Mac\n",
            "projects/beta/notes.md": "notes from another Mac\n",
            "projects/alpha/REFERENCE.md": "# alpha reference\nadded on another Mac\n"}


def git(path, *args, env=None) -> str:
    done = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, env=env)
    assert done.returncode == 0, f"git {' '.join(args)} in {path}: {done.stderr}"
    return done.stdout.strip()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def blob(repo, ref: str, rel: str):
    """A file's text at a ref, or None where the ref has no such file."""
    done = subprocess.run(["git", "-C", str(repo), "show", f"{ref}:{rel}"], capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else None


@pytest.fixture
def world(tmp_path):
    """A records repository published to a bare remote, the one checkout of it that two sessions share, and a clone
    that stands in for another Mac."""
    root = Path(os.path.realpath(tmp_path))
    remote, records, elsewhere = root / "records.git", root / "records", root / "elsewhere"
    git(root, "init", "-q", "--bare", "-b", "main", str(remote))
    git(root, "clone", "-q", str(remote), str(records))
    for rel, text in SEED.items():
        write(records / rel, text)
    git(records, "add", "-A")
    git(records, "commit", "-q", "-m", "Start")
    git(records, "push", "-q", "origin", "main")
    git(root, "clone", "-q", str(remote), str(elsewhere))
    return SimpleNamespace(root=root, remote=remote, records=records, elsewhere=elsewhere)


def publish_elsewhere(w, files: dict) -> str:
    """Another Mac publishes these files to the remote's main; returns its commit."""
    git(w.elsewhere, "pull", "-q", "--ff-only")
    for rel, text in files.items():
        write(w.elsewhere / rel, text)
    git(w.elsewhere, "add", "-A")
    git(w.elsewhere, "commit", "-q", "-m", "Update project records")
    git(w.elsewhere, "push", "-q", "origin", "main")
    return git(w.elsewhere, "rev-parse", "HEAD")


def both_mains_move(w, b_env=None, a_root=None) -> str:
    """The checkout's state on 2026-12-01: another Mac has published, session B holds a commit here that no remote has
    and work in progress (a tracked edit where the remote changed the file, an untracked file at a path the remote now
    tracks with other bytes, a staged new file), and session A has finished its own work (in `a_root`, its own
    worktree, when it has one). B's commit is made by hand, in B's shell (`b_env`). Returns B's commit."""
    w.upstream = publish_elsewhere(w, UPSTREAM)
    write(w.records / "projects/beta/plan.md", "beta plan\n")
    git(w.records, "add", "projects/beta/plan.md", env=b_env)
    git(w.records, "commit", "-q", "-m", "Update project records", "-o", "projects/beta/plan.md", env=b_env)  # never pushed
    mine = git(w.records, "rev-parse", "HEAD")
    for rel, text in B_WIP.items():
        write(w.records / rel, text)
    git(w.records, "add", "projects/beta/staged.md", env=b_env)
    for rel, text in A_WORK.items():
        write((a_root or w.records) / rel, text)
    return mine


def assert_a_published(w, before: str) -> None:
    """The remote's main moved only forward, past what the other Mac published, by A's own work and nothing else."""
    for ancestor in (before, w.upstream):
        assert git(w.remote, "merge-base", "--is-ancestor", ancestor, "main") == ""  # never forced
    assert sorted(git(w.remote, "diff", "--name-only", w.upstream, "main").splitlines()) == sorted(A_WORK)
    for rel, text in {**A_WORK, **UPSTREAM}.items():
        assert blob(w.remote, "main", rel) == text, rel  # A's work beside everything the other Mac published
    for rel in ("projects/beta/plan.md", "projects/beta/staged.md"):
        assert blob(w.remote, "main", rel) is None, rel  # B's commit and B's staged file stay B's


def assert_b_is_intact(w, b_commit: str, sid: str = "B") -> None:
    """Session B's uncommitted bytes, its staged file, its commit no remote holds and its claim, all as B left them:
    nothing stashed, moved or committed by another session."""
    for rel, text in B_WIP.items():
        assert (w.records / rel).read_text(encoding="utf-8") == text, rel
    assert git(w.records, "diff", "--cached", "--name-only") == "projects/beta/staged.md"
    assert git(w.records, "merge-base", "--is-ancestor", b_commit, "HEAD") == ""
    assert git(w.records, "stash", "list") == ""
    assert board.load(sid).claims == [f"{w.records}/projects/beta/**"]


def test_handoff_publishes_only_its_own_work_from_a_shared_checkout_where_both_mains_moved(world, capsys):
    """The reproduction: session A hands off through the ordinary entry point while B's work waits in the same
    checkout. A's work reaches the remote, integrated with what the other Mac published, from a clean checkout of the
    remote; nothing of B's goes with it, nothing of B's is touched, and B is told what keeps the checkout behind."""
    w = world
    assert cli.main(["--session", "A", "claim", f"{w.records}/projects/alpha", "--project", "alpha", "--goal", "finish alpha"]) == 0
    assert cli.main(["--session", "B", "claim", f"{w.records}/projects/beta", "--project", "beta", "--goal", "work on beta"]) == 0
    before = git(w.remote, "rev-parse", "main")
    b_commit = both_mains_move(w)
    capsys.readouterr()

    code = cli.main(["--session", "A", "handoff", "-m", "Update project records"])
    report = capsys.readouterr().out.rstrip().splitlines()
    assert code == 0 and report[-1].startswith("READY"), report

    assert_a_published(w, before)
    assert git(w.records, "status", "--porcelain", "--", "projects/alpha") == ""  # A's work is committed here too
    assert_b_is_intact(w, b_commit)
    told = " ".join(m["text"] for m in board.inbox("B"))
    assert "projects/beta/notes.md" in told and b_commit[:12] in told, told  # the owner hears what waits
    assert git(w.records, "worktree", "list", "--porcelain").count("worktree ") == 1  # no integration checkout left


# --- The same scenario as Claude Code and Codex run it: their hooks, their shells' session variables, the CLI and the
# commit check through the launchers the installer writes ------------------------------------------------------------

SEATS = {"claude-code": "5c3d0e7a-91b4-4f6e-8a2d-6b7c1e9f0a12", "codex": "01a2f3c4-5d6e-7f80-91a2-b3c4d5e6f708"}
IDENTITY = ("SYNTHESIS_SESSION", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MUSE_SESSION_ID", "MUSE_PLUGIN_ROOT")
EVENTS = {"SessionStart": "session-start", "UserPromptSubmit": "user-prompt-submit", "PreToolUse": "pre-tool-use"}
PAIRS = [("claude-code", "codex"), ("codex", "claude-code")]
HANDOFF = "synthesis handoff -m 'Update project records'"


class Seat:
    """One session as its harness runs it. Claude Code names the session to a shell command in CLAUDE_CODE_SESSION_ID
    and Codex in CODEX_THREAD_ID; both hand a hook the session in its payload, beside the transcript in the harness's
    own folder (a Codex hook process carries no CODEX_THREAD_ID)."""

    def __init__(self, harness: str, home: Path, cwd: Path):
        self.harness, self.sid, self.home, self.cwd = harness, SEATS[harness], home, cwd
        self.transcript = (Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / "-records" / f"{self.sid}.jsonl"
                           if harness == "claude-code" else Path(os.environ["CODEX_HOME"]) / "sessions" / "2026" / "12" / "01"
                           / f"rollout-2026-12-01T10-00-00-{self.sid}.jsonl")
        self.transcript.parent.mkdir(parents=True, exist_ok=True)
        self.transcript.touch()

    def shell(self) -> dict:
        env = {k: v for k, v in os.environ.items() if k not in IDENTITY}
        return {**env, **({"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": self.sid} if self.harness == "claude-code"
                          else {"CODEX_THREAD_ID": self.sid})}

    def synthesis(self, *args) -> subprocess.CompletedProcess:
        return subprocess.run([str(self.home / "bin" / "synthesis"), *args], capture_output=True, text=True,
                              env=self.shell(), cwd=str(self.cwd), timeout=300)

    def hook(self, event: str, **fields) -> dict:
        payload = {"session_id": self.sid, "transcript_path": str(self.transcript), "cwd": str(self.cwd),
                   "hook_event_name": event, **fields}
        done = subprocess.run([str(self.home / "bin" / "synthesis-hook"), EVENTS[event]], input=json.dumps(payload),
                              capture_output=True, text=True, timeout=120,
                              env={k: v for k, v in os.environ.items() if k not in IDENTITY})
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout) if done.stdout.strip() else {}

    def allowed(self, command: str) -> bool:
        """The guard's answer when this session's shell tool runs `command`: Bash in Claude Code, exec_command in Codex."""
        call = ({"tool_name": "Bash", "tool_input": {"command": command}} if self.harness == "claude-code"
                else {"tool_name": "exec_command", "tool_input": {"cmd": command, "workdir": str(self.cwd)}})
        return "permissionDecision" not in json.dumps(self.hook("PreToolUse", **call))


@pytest.fixture
def runtime(compiled_runtime, isolated_home):
    """This test's synthesis home with the runtime installed, its launchers in bin/, and git running the commit check
    as setup wires it (core.hooksPath in the global config), so every commit here passes through it."""
    subprocess.run(["git", "config", "--file", os.environ["GIT_CONFIG_GLOBAL"], "core.hooksPath",
                    str(isolated_home / "git-hooks")], check=True)
    return isolated_home


@pytest.mark.parametrize("a_harness,b_harness", PAIRS)
def test_the_shared_checkout_scenario_as_claude_code_and_codex_run_it_and_a_close_checkpoints(world, runtime, a_harness,
                                                                                            b_harness):
    """R15 in each harness: A publishes from a clean checkout of the remote and lands only its own work; B's
    uncommitted bytes, its commit and its claim stay as they were; B hears of it at its next prompt; B's close
    commits B's completed, claimed work in the shared checkout and publishes nothing."""
    w = world
    a, b = Seat(a_harness, runtime, w.records), Seat(b_harness, runtime, w.records)
    for seat in (a, b):
        seat.hook("SessionStart", source="startup")
    assert a.synthesis("claim", f"{w.records}/projects/alpha", "--project", "alpha", "--goal", "finish alpha").returncode == 0
    assert b.synthesis("claim", f"{w.records}/projects/beta", "--project", "beta", "--goal", "work on beta").returncode == 0
    assert (board.load(a.sid).harness, board.load(b.sid).harness) == (a_harness, b_harness)
    before = git(w.remote, "rev-parse", "main")
    b_commit = both_mains_move(w, b.shell())

    assert a.allowed(HANDOFF)
    done = a.synthesis("handoff", "-m", "Update project records")
    assert done.returncode == 0 and done.stdout.rstrip().splitlines()[-1].startswith("READY"), done.stdout + done.stderr
    assert_a_published(w, before)
    assert_b_is_intact(w, b_commit, b.sid)
    told = b.hook("UserPromptSubmit", prompt="carry on")["hookSpecificOutput"]["additionalContext"]
    assert f"Board message from {a.sid}" in told and "projects/beta/notes.md" in told, told

    published = git(w.remote, "rev-parse", "main")
    assert b.allowed("synthesis release")
    done = b.synthesis("release")
    assert done.returncode == 0, done.stdout + done.stderr
    assert board.load(b.sid).claims == []
    for rel, text in B_WIP.items():  # committed as B wrote it, and still there to read
        assert (w.records / rel).read_text(encoding="utf-8") == text and blob(w.records, "HEAD", rel) == text, rel
    assert git(w.records, "status", "--porcelain", "--", "projects/beta") == ""
    assert git(w.records, "merge-base", "--is-ancestor", b_commit, "HEAD") == ""
    assert git(w.remote, "rev-parse", "main") == published  # a close commits; publishing is the handoff's


@pytest.mark.parametrize("a_harness,b_harness", PAIRS)
def test_a_new_isolated_worktree_publishes_and_lands_as_claude_code_and_codex_run_it(world, runtime, a_harness, b_harness):
    """A session that works in a worktree of its own, made from the remote's main, publishes from a clean checkout once
    the remote has moved, lands its own worktree, and retires it; the shared checkout, where another session's work
    waits, is landed only where nothing of that work would be touched, and its owner is told why it waits."""
    w = world
    wt = w.root / "worktrees" / "alpha"
    a, b = Seat(a_harness, runtime, w.records), Seat(b_harness, runtime, w.records)
    for seat in (a, b):
        seat.hook("SessionStart", source="startup")
    assert b.synthesis("claim", f"{w.records}/projects/beta", "--project", "beta", "--goal", "work on beta").returncode == 0
    assert a.allowed(f"synthesis worktree create {w.records} {wt} session/alpha --from origin/main")
    made = a.synthesis("worktree", "create", str(w.records), str(wt), "session/alpha", "--from", "origin/main")
    assert made.returncode == 0, made.stderr
    a.cwd = wt
    before = git(w.remote, "rev-parse", "main")
    b_commit = both_mains_move(w, b.shell(), a_root=wt)

    assert a.allowed(HANDOFF)
    done = a.synthesis("handoff", "-m", "Update project records")
    assert done.returncode == 0 and done.stdout.rstrip().splitlines()[-1].startswith("READY"), done.stdout + done.stderr
    assert_a_published(w, before)
    assert git(wt, "rev-parse", "HEAD") == git(w.remote, "rev-parse", "main")  # its own worktree landed
    assert_b_is_intact(w, b_commit, b.sid)

    a.cwd = w.root
    retired = a.synthesis("worktree", "retire", str(wt))
    assert retired.returncode == 0 and not wt.exists(), retired.stdout + retired.stderr
    assert "Not landed" in retired.stdout and b.sid in retired.stdout, retired.stdout
    assert_b_is_intact(w, b_commit, b.sid)
    told = b.hook("UserPromptSubmit", prompt="carry on")["hookSpecificOutput"]["additionalContext"]
    assert f"Board message from {a.sid}" in told and b_commit[:12] in told, told


def test_a_close_from_a_plain_shell_commits_as_the_session_it_names(world, runtime):
    """`synthesis release --session <id>` from a shell no harness started: the commit check judges the commit as that
    session's, so its own claim never refuses it."""
    w = world
    plain = {k: v for k, v in os.environ.items() if k not in IDENTITY}
    run = lambda *args: subprocess.run([str(runtime / "bin" / "synthesis"), "--session", "S-plain", *args],  # noqa: E731
                                       capture_output=True, text=True, env=plain, timeout=300)
    assert run("claim", f"{w.records}/projects/alpha", "--project", "alpha").returncode == 0
    for rel, text in A_WORK.items():
        write(w.records / rel, text)
    done = run("release")
    assert done.returncode == 0, done.stdout + done.stderr
    assert all(blob(w.records, "HEAD", rel) == text for rel, text in A_WORK.items())


# --- Landing: a checkout moves to its remote past work the move does not touch, and never over any it does -----------

def test_a_shared_checkout_lands_past_another_projects_uncommitted_work(world):
    """Disjoint claims: B's uncommitted work in one project never keeps the checkout from landing what the remote
    published for another, and B's bytes are untouched."""
    w = world
    board.claim("B", [f"{w.records}/projects/beta/**"], project="beta")
    write(w.records / "projects/beta/CONTEXT.md", B_WIP["projects/beta/CONTEXT.md"])
    write(w.records / "projects/beta/notes.md", B_WIP["projects/beta/notes.md"])
    head = publish_elsewhere(w, {"projects/alpha/REFERENCE.md": UPSTREAM["projects/alpha/REFERENCE.md"],
                                 "projects/index.yaml": SEED["projects/index.yaml"] + "- id: gamma\n  status: active\n"})
    landed, why = worktree.land(str(w.records))
    assert landed and git(w.records, "rev-parse", "HEAD") == head, why
    for rel in ("projects/beta/CONTEXT.md", "projects/beta/notes.md"):
        assert (w.records / rel).read_text(encoding="utf-8") == B_WIP[rel]


@pytest.mark.parametrize("case", ["fast-forward", "added", "edited", "deleted", "intent", "late", "unreadable", "clear"])
def test_landing_keeps_the_staged_version_of_a_separate_file(world, case, monkeypatch):
    """A divergent update can reset the entire index even when the two trees agree at the staged path."""
    w = world
    board.claim("B", [f"{w.records}/projects/beta/**"], project="beta")
    if case != "fast-forward":
        write(w.records / "published.md", "shared\n")
        git(w.records, "add", "published.md")
        git(w.records, "commit", "-qm", "Local copy")
    before = git(w.records, "rev-parse", "HEAD")
    tip = publish_elsewhere(w, {"published.md": "shared\n", "another.md": "incoming\n"})
    rel = "projects/beta/" + ("CONTEXT.md" if case in ("edited", "deleted") else "extra.md")
    path = w.records / rel

    def stage():
        if case == "deleted":
            git(w.records, "rm", "-q", rel)
        else:
            write(path, "staged\n")
            git(w.records, "add", *(["-N"] if case == "intent" else []), rel)
        write(path, "working copy\n")

    if case == "late":
        check = integrate._blocking

        def concurrent(repo, changed):
            result = check(repo, changed)
            stage()
            return result

        monkeypatch.setattr(integrate, "_blocking", concurrent)
    elif case == "unreadable":
        read = integrate._git

        def interrupt(repo, *args, **kwargs):
            if args[:2] == ("diff", "--cached"):
                return subprocess.CompletedProcess(args, 128, "", "index unavailable")
            return read(repo, *args, **kwargs)

        monkeypatch.setattr(integrate, "_git", interrupt)
    elif case != "clear":
        stage()
    landed, why = worktree.land(str(w.records), session_id="A")
    move = case in ("fast-forward", "clear")
    assert landed == move and git(w.records, "rev-parse", "HEAD") == (tip if move else before), why
    if case == "unreadable":
        assert "index unavailable" in why
    elif case != "clear":
        if not move:
            assert rel in why and "staged" in why and "B" in why, why
            assert rel in " ".join(m["text"] for m in board.inbox("B"))
        assert path.read_text() == "working copy\n"
        assert blob(w.records, "", rel) == {"intent": "", "deleted": None}.get(case, "staged\n")
        if case == "intent":
            assert git(w.records, "status", "--porcelain", "--", rel) == "A " + rel


@pytest.mark.parametrize("kind", ["tracked edit", "staged edit", "untracked file", "ignored file"])
def test_landing_stops_where_the_remote_would_write_over_uncommitted_work_and_tells_its_owner(world, kind):
    """git itself would overwrite an ignored file there without a word; nothing here is written over, whoever's it is."""
    w = world
    board.claim("B", [f"{w.records}/projects/beta/**"], project="beta")
    rel = "projects/beta/CONTEXT.md" if kind.endswith("edit") else "projects/beta/notes.md"
    if kind == "ignored file":
        write(w.records / ".git" / "info" / "exclude", "notes.md\n")
    write(w.records / rel, B_WIP[rel])
    if kind == "staged edit":
        git(w.records, "add", rel)
    before = git(w.records, "rev-parse", "HEAD")
    publish_elsewhere(w, UPSTREAM)
    landed, why = worktree.land(str(w.records))
    assert not landed and rel in why and "B" in why, why
    assert git(w.records, "rev-parse", "HEAD") == before and (w.records / rel).read_text(encoding="utf-8") == B_WIP[rel]
    assert rel in " ".join(m["text"] for m in board.inbox("B"))


@pytest.mark.parametrize("setting,operation", [
    (".mcp.json", "add"), ("apps/editor/.claude/settings.json", "replace"),
    ("apps/editor/.claude/settings.local.json", "delete"), ("sub/.mcp.json", "diverged"),
])
def test_landing_stops_before_a_reserved_setting_can_leave_a_partial_checkout(world, setting, operation, monkeypatch):
    w = world
    # A repository may already track a path ignored by the developer's global excludes.
    git(w.elsewhere, "config", "core.excludesFile", os.devnull)
    if operation in ("replace", "delete"):
        publish_elsewhere(w, {setting: "{}\n"})
        git(w.records, "pull", "--ff-only", "-q")
    changes = {"updates.txt": "new\n"}
    if operation == "delete":
        git(w.elsewhere, "rm", "-q", setting)
    else:
        changes[setting] = "{ }\n"
    if operation == "diverged":
        write(w.records / "updates.txt", changes["updates.txt"])
        git(w.records, "add", "updates.txt")
        git(w.records, "commit", "-q", "-m", "The same content locally")
    published = publish_elsewhere(w, changes)
    head = git(w.records, "rev-parse", "HEAD")
    write(w.records / "draft", "staged\n")
    git(w.records, "add", "draft")
    write(w.records / "draft", "edited\n")
    before = git(w.records, "write-tree")
    moves = []
    call = integrate._git

    def observe(repo, *args, **kwargs):
        if args[0] in ("merge", "reset"):
            moves.append(args[0])
        return call(repo, *args, **kwargs)

    monkeypatch.setattr(integrate, "_git", observe)
    landed, why = worktree.land(str(w.records))
    assert git(w.records, "rev-parse", "origin/main") == published
    assert not moves and not landed and setting in why and "reserved" in why, (moves, why)
    assert git(w.records, "rev-parse", "HEAD") == head and git(w.records, "write-tree") == before
    assert (w.records / "draft").read_text() == "edited\n"
    if operation in ("replace", "delete"):
        assert (w.records / setting).read_text() == "{}\n"
    else:
        assert not (w.records / setting).exists()


@pytest.mark.parametrize("config", ["read", "unreadable"])
def test_landing_leaves_a_file_a_guard_reads_to_the_principals_code(world, write_config, config):
    """`synthesis worktree retire` tidied up a merged work copy and moved the main checkout, and with it the disclosure
    ledger the commit check reads there, while that very change waited for the principal's code (2026-12-26). A merge by
    hand is held; the landing was not."""
    w, ledger = world, "disclosure/ledger.yaml"
    publish_elsewhere(w, {ledger: "names: []\n"})
    git(w.records, "pull", "--ff-only", "-q")
    write_config({"disclosure_ledger": str(w.records / ledger)})
    if config == "unreadable":  # what the hook last kept of it holds
        paths.keep_trusted(paths.config())
        paths.config_file().write_text("{", encoding="utf-8")
    head = git(w.records, "rev-parse", "HEAD")
    publish_elsewhere(w, {ledger: "names: [one]\n", "notes.md": "new\n"})
    landed, why = worktree.land(str(w.records))
    assert not landed and ledger in why and "principal's code" in why and "merge --ff-only origin/main" in why, why
    assert git(w.records, "rev-parse", "HEAD") == head and (w.records / ledger).read_text(encoding="utf-8") == "names: []\n"
    git(w.records, "merge", "--ff-only", "-q", "origin/main")  # as the principal's code lets it
    tip = publish_elsewhere(w, {"notes.md": "newer\n"})
    landed, why = worktree.land(str(w.records))
    assert landed and git(w.records, "rev-parse", "HEAD") == tip, why  # the ledger did not change: an ordinary landing


def test_unchanged_reserved_settings_allow_an_ordinary_landing(world):
    w = world
    publish_elsewhere(w, {".mcp.json": "{}\n"})
    git(w.records, "pull", "--ff-only", "-q")
    tip = publish_elsewhere(w, {"sample.mcp.json": "example\n", ".claude/settings.json.example": "example\n"})
    landed, why = worktree.land(str(w.records))
    assert landed and git(w.records, "rev-parse", "HEAD") == tip, why
    assert (w.records / ".mcp.json").read_text() == "{}\n"


@pytest.mark.parametrize("inspection", ["diff", "status", "operation"])
def test_landing_stops_when_it_cannot_check_the_files_or_git_operation(world, monkeypatch, inspection):
    w = world
    rel = "projects/beta/notes.md"
    write(w.records / ".git" / "info" / "exclude", "notes.md\n")
    write(w.records / rel, B_WIP[rel])
    before = git(w.records, "rev-parse", "HEAD")
    publish_elsewhere(w, UPSTREAM)
    real = integrate._git

    def read(repo, *args, **kwargs):
        if args[0] == inspection or (inspection == "operation" and args[:3] == ("rev-parse", "--git-path", "MERGE_HEAD")):
            return subprocess.CompletedProcess(args, 128, "", "inspection interrupted")
        return real(repo, *args, **kwargs)

    monkeypatch.setattr(integrate, "_git", read)
    landed, why = worktree.land(str(w.records))
    assert not landed and "inspection interrupted" in why, why
    assert git(w.records, "rev-parse", "HEAD") == before
    assert (w.records / rel).read_text() == B_WIP[rel]


def test_landing_respects_a_clean_file_held_by_a_peer_until_the_claim_is_released(world):
    w = world
    rel = "projects/beta/CONTEXT.md"
    board.claim("B", [str(w.records / rel)], project="beta")
    before = git(w.records, "rev-parse", "HEAD")
    tip = publish_elsewhere(w, UPSTREAM)
    landed, why = worktree.land(str(w.records), session_id="A")
    assert not landed and rel in why and "B" in why, why
    assert git(w.records, "rev-parse", "HEAD") == before
    assert (w.records / rel).read_text() == SEED[rel]
    board.release("B", [str(w.records / rel)])
    board.claim("A", [str(w.records / rel)], project="alpha")
    assert worktree.land(str(w.records), session_id="A")[0]
    assert git(w.records, "rev-parse", "HEAD") == tip
    assert (w.records / rel).read_text() == UPSTREAM[rel]


@pytest.mark.parametrize("payload", ["{", '{"session":"B","schema":999}'])
def test_landing_holds_if_a_peer_claim_cannot_be_read(world, payload):
    w = world
    before = git(w.records, "rev-parse", "HEAD")
    publish_elsewhere(w, UPSTREAM)
    write(board._session_file("B"), payload)
    landed, why = worktree.land(str(w.records), session_id="A")
    assert not landed and "claims" in why and "B.json" in why
    assert git(w.records, "rev-parse", "HEAD") == before


def test_landing_keeps_a_new_commit_made_during_inspection(world, monkeypatch):
    w = world
    write(w.records / "copy.md", "both machines\n")
    git(w.records, "add", "copy.md")
    git(w.records, "commit", "-qm", "Local version")
    publish_elsewhere(w, {**UPSTREAM, "copy.md": "both machines\n"})
    read = integrate._blocking

    def during_check(repo, changed):
        result = read(repo, changed)
        write(w.records / "peer.md", "another session\n")
        git(w.records, "add", "peer.md")
        git(w.records, "commit", "-qm", "New local work")
        return result

    monkeypatch.setattr(integrate, "_blocking", during_check)
    landed, why = worktree.land(str(w.records))
    assert not landed and "changed during inspection" in why
    assert blob(w.records, "HEAD", "peer.md") == "another session\n"
    assert (w.records / "peer.md").read_text() == "another session\n"


def _published_copy(w) -> tuple:
    """The checkout holds a commit whose files the remote holds under another commit id: (the local tip, the remote's)."""
    write(w.records / "published.md", "shared\n")
    git(w.records, "add", "published.md")
    git(w.records, "commit", "-qm", "Local copy")
    return git(w.records, "rev-parse", "HEAD"), publish_elsewhere(w, {"published.md": "shared\n"})


def test_a_checkout_that_holds_only_published_copies_lands_past_staged_work_and_writes_no_file(world):
    """Records published from a clean copy leave the checkout with the same files under other commit ids. Moving it to
    the remote's main then changes no file and no index entry, so it needs no clean index: only the branch moves, and
    a peer's staged file, its unstaged edit of that file and its other work in progress stay exactly as they were."""
    w = world
    board.claim("B", [f"{w.records}/projects/beta/**"], project="beta")
    before, tip = _published_copy(w)
    rel = "projects/beta/extra.md"
    write(w.records / rel, "staged\n")
    git(w.records, "add", rel)
    write(w.records / rel, "working copy\n")
    write(w.records / "projects/beta/CONTEXT.md", B_WIP["projects/beta/CONTEXT.md"])
    index, status = git(w.records, "ls-files", "--stage"), git(w.records, "status", "--porcelain")
    landed, why = worktree.land(str(w.records), session_id="A")
    assert landed and git(w.records, "rev-parse", "HEAD") == tip and "holds every commit it held" in why, why
    assert git(w.records, "rev-parse", "HEAD@{1}") == before  # the old tip stays in the reflog
    assert git(w.records, "ls-files", "--stage") == index and git(w.records, "status", "--porcelain") == status
    assert (w.records / rel).read_text() == "working copy\n" and blob(w.records, "", rel) == "staged\n"
    assert (w.records / "projects/beta/CONTEXT.md").read_text() == B_WIP["projects/beta/CONTEXT.md"]
    assert board.inbox("B") == []  # nothing of B's kept the checkout back, so B is told nothing


def test_a_commit_made_as_the_branch_is_moved_stays_on_it(world, monkeypatch):
    """The last look at HEAD and the move are two git commands. Where the move changes no file, the branch moves only
    if it is still at the commit that was inspected, so a commit a peer makes between the two stays on the branch
    with its file in the working tree."""
    w = world
    _published_copy(w)
    run, made = integrate._git, []

    def at_the_move(repo, *args, **kwargs):
        if args[:1] in (("update-ref",), ("reset",)) and not made:
            write(w.records / "peer.md", "another session\n")
            git(w.records, "add", "peer.md")
            git(w.records, "commit", "-qm", "New local work")
            made.append(git(w.records, "rev-parse", "HEAD"))
        return run(repo, *args, **kwargs)

    monkeypatch.setattr(integrate, "_git", at_the_move)
    landed, why = worktree.land(str(w.records))
    assert made and not landed and "Not landed" in why, why
    assert git(w.records, "rev-parse", "HEAD") == made[0] and blob(w.records, "HEAD", "peer.md") == "another session\n"
    assert (w.records / "peer.md").read_text() == "another session\n"


@pytest.mark.parametrize("began,state", [("merge", "MERGE_HEAD"), ("cherry-pick", "CHERRY_PICK_HEAD")])
def test_landing_leaves_a_merge_or_cherry_pick_someone_began_in_the_checkout_as_it_is(world, began, state):
    """A checkout where someone began integrating by hand, stopped at a conflict they then resolved and staged, is not
    moved: `git reset --keep` would end a cherry-pick for them (git refuses it only for a merge). Here every commit
    it holds is on the remote already, by content, so nothing else would keep it back."""
    w = world
    late = {"projects/index.yaml": SEED["projects/index.yaml"] + "- id: gamma\n  status: active\n"}
    publish_elsewhere(w, {**late, "projects/alpha/x.md": "x\n"})
    git(w.records, "checkout", "-q", "-b", "side")
    write(w.records / "projects/index.yaml", SEED["projects/index.yaml"] + "- id: delta\n  status: active\n")
    git(w.records, "commit", "-q", "-am", "Update project records")
    git(w.records, "checkout", "-q", "main")
    for rel, text in {**late, "projects/alpha/x.md": "x\n"}.items():  # the same change as the remote's, made here
        write(w.records / rel, text)
    git(w.records, "add", "-A")
    git(w.records, "commit", "-q", "-m", "Update the records here")
    assert subprocess.run(["git", "-C", str(w.records), began, "side"], capture_output=True).returncode  # a conflict
    resolved = SEED["projects/index.yaml"] + "- id: gamma\n  status: active\n- id: delta\n  status: active\n"
    write(w.records / "projects/index.yaml", resolved)
    git(w.records, "add", "projects/index.yaml")  # resolved and staged, not yet committed
    head = git(w.records, "rev-parse", "HEAD")
    landed, why = worktree.land(str(w.records))
    assert not landed and began in why, why
    assert git(w.records, "rev-parse", "HEAD") == head and (w.records / ".git" / state).exists()
    assert git(w.records, "show", ":projects/index.yaml") + "\n" == resolved  # the resolution stays staged


def test_after_publishing_the_shared_checkout_lands_past_work_the_remote_does_not_touch(world, capsys):
    """Once A's work is published, the shared checkout moves to the remote's main (A's own commit there is replaced by
    its published copy), so it keeps no divergence for the next session, while B's work in progress stays as it is."""
    w = world
    board.claim("A", [f"{w.records}/projects/alpha/**"], project="alpha")
    board.claim("B", [f"{w.records}/projects/beta/**"], project="beta")
    publish_elsewhere(w, {"projects/alpha/REFERENCE.md": UPSTREAM["projects/alpha/REFERENCE.md"]})
    write(w.records / "projects/beta/CONTEXT.md", B_WIP["projects/beta/CONTEXT.md"])
    for rel, text in A_WORK.items():
        write(w.records / rel, text)
    assert cli.main(["--session", "A", "handoff"]) == 0, capsys.readouterr()
    assert git(w.records, "rev-parse", "HEAD") == git(w.remote, "rev-parse", "main")
    assert blob(w.remote, "main", "projects/alpha/CONTEXT.md") == A_WORK["projects/alpha/CONTEXT.md"]
    assert (w.records / "projects/beta/CONTEXT.md").read_text(encoding="utf-8") == B_WIP["projects/beta/CONTEXT.md"]
    assert (w.records / "projects/alpha/REFERENCE.md").read_text(encoding="utf-8") == UPSTREAM["projects/alpha/REFERENCE.md"]


# --- Publishing: whole or not at all, with every hook, and only this session's own commits ----------------------------

def test_work_that_conflicts_with_the_remote_is_refused_whole_and_nothing_is_left_behind(world, capsys):
    w = world
    board.claim("A", [f"{w.records}/projects/alpha/**"], project="alpha")
    remote_head = publish_elsewhere(w, {"projects/alpha/CONTEXT.md": "# alpha\nstate: changed on another Mac\n",
                                        "projects/alpha/REFERENCE.md": UPSTREAM["projects/alpha/REFERENCE.md"]})
    for rel, text in A_WORK.items():
        write(w.records / rel, text)
    assert cli.main(["--session", "A", "handoff"]) == 1
    report = capsys.readouterr().out
    assert "projects/alpha/CONTEXT.md" in report and "conflict" in report and "NOT READY" in report, report
    assert git(w.remote, "rev-parse", "main") == remote_head  # nothing of A's went out, not even decisions.md
    for rel, text in A_WORK.items():  # A's work is committed here, as A wrote it, for A to reconcile
        assert blob(w.records, "HEAD", rel) == text and (w.records / rel).read_text(encoding="utf-8") == text
    assert git(w.records, "worktree", "list", "--porcelain").count("worktree ") == 1


@pytest.mark.parametrize("only", [[], ["--records-only", "CONTEXT.md"]], ids=["everything", "selected"])
def test_two_macs_cannot_publish_an_unreviewed_combination_of_one_project_record(world, write_config, clean_checkouts, capsys, only):
    """Disjoint lines can be inconsistent. One Mac changes the decision, the other its next step."""
    w = world
    write_config({"knowledge_roots": [str(w.records)]})
    name = "projects/alpha/CONTEXT.md"
    start = "# alpha\nDecision: pending\n\n## Checks\nAll checks passed.\n\nNext: wait\n"
    publish_elsewhere(w, {name: start})
    git(w.records, "pull", "--ff-only", "origin", "main")
    board.claim("A", [str(w.records / name)], project="alpha")
    proposed = start.replace("Next: wait", "Next: deploy")
    write(w.records / name, proposed)
    remote_head = publish_elsewhere(w, {name: start.replace("pending", "declined")})
    result = cli.main(["--session", "A", "handoff", *only])
    report = capsys.readouterr().out
    assert git(w.remote, "rev-parse", "main") == remote_head, blob(w.remote, "main", name)
    assert result == 1 and ("differ from the selected checkpoint" in report if only else "NOT READY" in report and name in report)
    assert clean_checkouts() == [{name}]  # the combination was made and judged there, and given up
    assert blob(w.records, "HEAD", name) == (w.records / name).read_text() == proposed


def test_a_remote_that_moves_while_the_work_is_published_is_read_again_and_the_work_goes_on_top(world, capsys):
    w = world
    board.claim("A", [f"{w.records}/projects/alpha/**"], project="alpha")
    publish_elsewhere(w, {"projects/alpha/REFERENCE.md": UPSTREAM["projects/alpha/REFERENCE.md"]})
    raced = w.root / "raced"
    hook = w.records / ".git" / "hooks" / "pre-push"  # the first push meets another Mac's push, made just before it lands
    hook.write_text("#!/bin/sh\nunset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR\n"
                    f"[ -e '{raced}' ] && exit 0\ntouch '{raced}'\n"
                    f"git -C '{w.elsewhere}' pull -q --ff-only && echo late > '{w.elsewhere}/projects/index.yaml' && "
                    f"git -C '{w.elsewhere}' commit -qam late && git -C '{w.elsewhere}' push -q origin main\n", encoding="utf-8")
    hook.chmod(0o755)
    for rel, text in A_WORK.items():
        write(w.records / rel, text)
    assert cli.main(["--session", "A", "handoff"]) == 0, capsys.readouterr()
    assert raced.exists() and blob(w.remote, "main", "projects/index.yaml") == "late\n"
    for rel, text in A_WORK.items():
        assert blob(w.remote, "main", rel) == text


def test_a_writer_published_during_push_stops_the_retry_even_for_different_files(world, capsys):
    w = world
    rel = "projects/alpha/REFERENCE.md"
    board.claim("A", [str(w.records / rel)], project="alpha")
    write(w.records / rel, "keep this locally\n")
    other = f"**Record writer:** {project.writer_id('B')}\n"
    write(w.elsewhere / "projects/alpha/CONTEXT.md", other)
    git(w.elsewhere, "commit", "-qam", "Update records")
    hook = w.records / ".git/hooks/pre-push"
    hook.write_text("#!/bin/sh\nunset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR\n"
                    f"git -C '{w.elsewhere}' push -q origin main\n")
    hook.chmod(0o755)
    assert cli.main(["--session", "A", "handoff"]) == 1
    assert project.contribution("A") in capsys.readouterr().out
    assert blob(w.remote, "main", rel) == SEED[rel]
    assert blob(w.remote, "main", "projects/alpha/CONTEXT.md") == other
    assert blob(w.records, "HEAD", rel) == "keep this locally\n"


def test_every_hook_runs_for_the_commit_made_in_the_clean_checkout(world, capsys):
    """The published commit is made with `git commit`, never a cherry-pick's own commit, so the commit hooks judge it."""
    w = world
    log = w.root / "hooks.log"
    hook = w.records / ".git" / "hooks" / "pre-commit"
    hook.write_text(f"#!/bin/sh\ngit rev-parse --show-toplevel >> '{log}'\n", encoding="utf-8")
    hook.chmod(0o755)
    board.claim("A", [f"{w.records}/projects/alpha/**"], project="alpha")
    publish_elsewhere(w, {"projects/alpha/REFERENCE.md": UPSTREAM["projects/alpha/REFERENCE.md"]})
    for rel, text in A_WORK.items():
        write(w.records / rel, text)
    assert cli.main(["--session", "A", "handoff"]) == 0, capsys.readouterr()
    ran = log.read_text(encoding="utf-8").split()
    assert ran[0] == str(w.records) and len(ran) == 2 and ran[1] != str(w.records), ran


def test_a_worktree_branched_from_a_main_that_holds_anothers_commit_publishes_only_its_own(world, capsys):
    """A commit on another local branch is not this session's, though this worktree's claim covers its paths: B's
    commit on the shared main stays B's to publish."""
    w = world
    board.claim("B", [f"{w.records}/projects/beta/**"], project="beta")
    write(w.records / "projects/beta/plan.md", "beta plan\n")
    git(w.records, "add", "projects/beta/plan.md")
    git(w.records, "commit", "-q", "-m", "Update project records", "-o", "projects/beta/plan.md")
    wt = w.root / "worktrees" / "alpha"
    worktree.create(str(w.records), str(wt), "session/alpha", "main", session_id="A")
    git(wt, "branch", "-q", "--set-upstream-to=origin/main")
    for rel, text in A_WORK.items():
        write(wt / rel, text)
    assert cli.main(["--session", "A", "handoff"]) == 0, capsys.readouterr()
    assert blob(w.remote, "main", "projects/beta/plan.md") is None
    assert all(blob(w.remote, "main", rel) == text for rel, text in A_WORK.items())


def test_a_commit_is_this_sessions_by_the_commits_log_else_by_its_claims_and_its_branch_alone(world):
    """The commits log decides a commit it records, so another live session's checkpoint is never this session's, even
    inside its claims, and this session's own is, wherever it lies. A commit made by hand, or a checkpoint of a session
    no longer on the board, is this session's inside its claims while no other local branch holds it."""
    from synthesis import integrate
    w = world
    board.claim("A", [f"{w.records}/projects/alpha/**"], project="alpha")
    board.claim("B", [f"{w.records}/projects/beta/**"], project="beta")

    def made(rel: str, session: str = "") -> str:
        write(w.records / rel, rel + "\n")
        git(w.records, "add", rel)
        git(w.records, "commit", "-q", "-m", "Update project records", "-o", rel)
        sha = git(w.records, "rev-parse", "HEAD")
        if session:
            checkout._append("commits.jsonl", {"session": session, "repo": str(w.records), "sha": sha})
        return sha
    by_hand, of_b, of_gone = made("projects/alpha/a.md"), made("projects/alpha/b.md", "B"), made("projects/alpha/c.md", "GONE")
    outside, own = made("projects/beta/d.md"), made("projects/index.yaml", "A")
    base = git(w.remote, "rev-parse", "main")
    found = integrate.commits(w.records, f"{base}..HEAD")
    assert [c["sha"] for c in found] == [by_hand, of_b, of_gone, outside, own]
    claims = board.load("A").claims
    assert [c["sha"] for c in integrate.owned(w.records, found, "A", claims, "main", base)] == [by_hand, of_gone, own]
    git(w.records, "branch", "-q", "side")  # another local branch now holds them all
    assert [c["sha"] for c in integrate.owned(w.records, found, "A", claims, "main", base)] == [own]


def test_handoff_resolves_claims_once_per_ownership_check_and_refreshes_them_on_retry(world, monkeypatch):
    """The same files can occur in many unpublished commits. Never walk the filesystem for every claim/file pair."""
    from synthesis import integrate
    w = world
    base = git(w.remote, "rev-parse", "main")
    alias = w.root / "checkout-link"
    alias.symlink_to(w.records / "projects/alpha", target_is_directory=True)
    claims = [str(w.root / "elsewhere" / str(i)) for i in range(40)] + [str(alias / "notes-*" / "**")]
    expected = []
    for folder in ("alpha", "beta", "alpha"):
        file = f"projects/{folder}/notes-one/entry.md"
        write(w.records / file, folder + str(len(expected)))
        git(w.records, "add", file)
        git(w.records, "commit", "-qm", "Update records")
        expected.append(git(w.records, "rev-parse", "HEAD"))
    found = integrate.commits(w.records, f"{base}..HEAD")
    normalize, calls = board.normalize, []

    def traced(path):
        calls.append(path)
        return normalize(path)

    monkeypatch.setattr(board, "normalize", traced)
    for owner in ("alpha", "beta"):
        if owner == "beta":
            alias.rename(w.root / "first-link")
            alias.symlink_to(w.records / "projects/beta", target_is_directory=True)
        calls.clear()
        kept = integrate.owned(w.records, found, "A", claims, "main", base)
        assert [c["sha"] for c in kept] == (expected[::2] if owner == "alpha" else [expected[1]])
        assert len(calls) <= len(claims) + len(found)


def test_resume_reads_records_published_from_a_clean_checkout_as_published(world, capsys, write_config):
    """A's commit in the shared checkout and its published copy hold one change: resume names what the checkout
    still lacks and how to land it, and calls nothing of A's unpushed or a conflict."""
    w = world
    write_config({"knowledge_roots": [str(w.records)]})
    assert cli.main(["--session", "A", "claim", f"{w.records}/projects/alpha", "--project", "alpha"]) == 0
    assert cli.main(["--session", "B", "claim", f"{w.records}/projects/beta", "--project", "beta"]) == 0
    both_mains_move(w)
    assert cli.main(["--session", "A", "handoff"]) == 0, capsys.readouterr()
    git(w.records, "fetch", "-q", "origin")
    told = project.resume("alpha", "A2")
    assert "unpushed" not in told and "CONFLICT" not in told, told
    assert "synthesis worktree land" in told, told


# --- The clean checkout of a large repository: the files of the published commits, or every file where a hook may read any

LIBRARY = {f"library/{n:02}.md": f"page {n}\n" for n in range(60)}  # only a checkout of the whole repository holds all these


@pytest.fixture
def library(world):
    """The records repository with sixty more files and a folder of two, here and on the remote."""
    publish_elsewhere(world, {**LIBRARY, "library/parts/one.md": "one\n", "library/parts/two.md": "two\n"})
    git(world.records, "pull", "-q", "--ff-only")
    return world


def names(repo, *args) -> set:
    """The paths a git command lists with -z."""
    return set(git(repo, *args).split("\0")) - {""}


def hands_off(w, capsys) -> tuple:
    """Session A, which holds the whole checkout, hands off: (the exit code, what it said)."""
    board.claim("A", [f"{w.records}/**"], project="alpha")
    return cli.main(["--session", "A", "handoff"]), capsys.readouterr().out


def test_two_files_go_out_of_a_large_repository_from_a_clean_checkout_of_those_two(runtime, library, clean_checkouts, slow_disk, capsys):
    """2027-01-01: the clean checkout was made with every file of the repository. In a large one, on a busy Mac, that took longer
    than a git command may, so nothing was published when two small files were to go out. A file that is not there is not taken
    for deleted, the commit check judges the commit as anywhere, no setting the repository's other checkouts read is changed,
    and nothing of the clean checkout is left."""
    w, settings = library, (library.records / ".git/config").read_bytes()
    w.upstream = publish_elsewhere(w, UPSTREAM)
    for rel, text in A_WORK.items():
        write(w.records / rel, text)
    code, said = hands_off(w, capsys)
    assert code == 0, said
    assert clean_checkouts() == [set(A_WORK)]
    assert names(w.remote, "diff", "--name-only", "-z", w.upstream, "main") == set(A_WORK)
    assert git(w.records, "worktree", "list", "--porcelain").count("worktree ") == 1 and os.listdir(slow_disk) == []
    assert (w.records / ".git/config").read_bytes() == settings


def test_every_kind_of_change_arrives_whole_from_a_clean_checkout_of_its_own_files(library, clean_checkouts, capsys):
    """A rename, a deletion, a new mode, a link, a file made a folder and the reverse, and names with a space, a line break or
    another script: the remote gets the session's change to the byte and the mode, and nothing about a file that was not there."""
    w, top = library, library.records / "library"
    (top / "01.md").rename(top / "page one.md")
    (top / "02.md").unlink()
    (top / "03.md").chmod(0o755)
    (top / "04.md").unlink()
    (top / "04.md").symlink_to("05.md")
    (top / "06.md").unlink()
    write(top / "06.md" / "part one.md", "one\n")
    shutil.rmtree(top / "parts")
    write(top / "parts", "one file now\n")
    for name in ("a line\nbreak", "日本語 é", "star*[x]?", "-dash", '!#quo"te\\'):
        write(top / name, name)
    git(w.records, "add", "-A")
    git(w.records, "commit", "-q", "-m", "Update project records")
    mine = git(w.records, "rev-parse", "HEAD")
    w.upstream = publish_elsewhere(w, UPSTREAM)
    code, said = hands_off(w, capsys)
    assert code == 0, said
    change = ("diff-tree", "-r", "-z", "--no-renames")
    assert git(w.remote, *change, w.upstream, "main") == git(w.records, *change, f"{mine}^", mine)
    touched = names(w.records, *change, "--name-only", f"{mine}^", mine)
    assert len(touched) == 15 and clean_checkouts() == [touched & names(w.records, "ls-tree", "-r", "-z", "--name-only", mine)]


@pytest.mark.parametrize("conflict", [False, True])
def test_of_several_commits_one_the_remote_holds_is_skipped_and_one_in_conflict_stops_them_all(library, clean_checkouts, capsys, conflict):
    w, rel, same = library, "projects/alpha/CONTEXT.md", {"library/agreed.md": "both Macs wrote this\n"}
    for name, text in {**same, "library/first.md": "first\n", rel: A_WORK[rel]}.items():
        write(w.records / name, text)
        git(w.records, "add", name)
        git(w.records, "commit", "-q", "-m", f"Update {name}")
    w.upstream = publish_elsewhere(w, {**same, **({rel: "# alpha\nstate: changed on another Mac\n"} if conflict else {})})
    code, said = hands_off(w, capsys)
    if conflict:
        assert code == 1 and f"(Update {rel}) has a conflict with origin/main in {rel}; nothing was pushed" in said, said
        assert git(w.remote, "rev-parse", "main") == w.upstream
    else:
        assert code == 0, said
        went = git(w.remote, "log", "--reverse", "--format=%s", f"{w.upstream}..main").splitlines()
        assert went == ["Update library/first.md", f"Update {rel}"]
        assert names(w.remote, "diff", "--name-only", "-z", w.upstream, "main") == {"library/first.md", rel}
    assert clean_checkouts() == [{"library/first.md"}, {"library/first.md", rel}][:1 if conflict else 2]


def test_the_repositorys_merge_attributes_and_a_rename_decide_in_the_clean_checkout_too(library, clean_checkouts, capsys):
    """Git reads `.gitattributes` from disk alone while it merges. Without it, two Macs' lines of a log, which the repository
    says to keep side by side, were a conflict."""
    w, log = library, "journal/day.log"
    publish_elsewhere(w, {"journal/.gitattributes": "*.log merge=union\n", log: "start\n"})
    git(w.records, "pull", "-q", "--ff-only")
    write(w.records / log, "start\nhere\n")
    write(w.records / "library/05.md", "A's page\n")
    git(w.elsewhere, "mv", "library/05.md", "library/five.md")
    publish_elsewhere(w, {log: "start\nthere\n"})
    code, said = hands_off(w, capsys)
    assert code == 0 and blob(w.remote, "main", log) == "start\nthere\nhere\n", said
    assert blob(w.remote, "main", "library/five.md") == "A's page\n" and blob(w.remote, "main", "library/05.md") is None
    assert clean_checkouts() == [{"journal/.gitattributes", log, "library/five.md"}]


OWN = {  # a program of the repository's own: the folder it is in, its name there, and the settings by which git finds it
    "a tracked hook": ("elsewhere", ".githooks/pre-commit", {}),
    "a tracked hook new with this work": ("records", ".githooks/pre-commit", {}),
    "this clone's hook, after the commit check": ("records", ".git/hooks/commit-msg", {}),
    "this clone's hook": ("records", ".git/hooks/pre-commit", {}),
    "a hooks folder of its own": ("root", "hooks/pre-commit", {"core.hooksPath": "{root}/hooks"}),
    "a hook in git's configuration": ("root", "hook", {"hook.own.event": "pre-commit", "hook.own.command": "'{root}/hook'"}),
    "a merge driver": ("root", "driver", {"merge.own.driver": "'{root}/driver' && git merge-file -q --union %A %O %B"}),
}


@pytest.mark.parametrize("program", OWN)
def test_a_program_of_the_repositorys_own_finds_every_file_however_long_the_copy_takes(library, slow_disk, request, capsys, program):
    """A hook of the repository's own may read any file of it, so unless the repository says which, the clean checkout holds them
    all, and git gets the time a long copy takes. A tracked hook missing from it would not run, and nobody would be told."""
    w, log, journal = library, library.root / "ran", "journal/day.log"
    if "tracked" in program or "commit check" in program:  # the check runs these after itself
        request.getfixturevalue("runtime")
    publish_elsewhere(w, {".gitattributes": "*.log merge=own\n", journal: "start\n"})
    folder, name, settings = OWN[program]
    own = getattr(w, folder) / name
    write(own, f"#!/bin/sh\npwd -P >> '{log}'\ntest -f library/07.md\n")
    own.chmod(0o755)
    publish_elsewhere(w, {"library/more.md": "more\n"})
    git(w.records, "pull", "-q", "--ff-only")
    for key, value in settings.items():
        git(w.records, "config", key, value.format(root=w.root))
    publish_elsewhere(w, {journal: "start\nthere\n"} if program == "a merge driver" else UPSTREAM)
    write(w.records / journal, "start\nhere\n")
    code, said = hands_off(w, capsys)
    assert code == 0 and "here\n" in blob(w.remote, "main", journal), said
    ran = {os.path.dirname(top) for top in log.read_text(encoding="utf-8").splitlines()} if log.exists() else set()
    if not ran and "configuration" in program:
        pytest.skip("this git runs no hook that its configuration names")
    assert os.path.realpath(slow_disk) in ran and os.listdir(slow_disk) == []


def test_a_repository_that_says_what_its_hooks_read_is_copied_no_further(runtime, library, clean_checkouts, slow_disk, capsys):
    """2027-01-01: the large repository that two files could not leave has a hook of its own, and a hook may read any file."""
    w, log, hook = library, library.root / "ran", library.elsewhere / ".githooks/pre-commit"
    write(hook, f"#!/bin/sh\necho \"$(pwd -P) $(find library -type f)\" >> '{log}'\ntest -f library/parts/one.md\n")
    hook.chmod(0o755)
    publish_elsewhere(w, {".githooks/reads": "# what it reads\n/library/parts/\n!/library/parts/two.md\n"})
    git(w.records, "pull", "-q", "--ff-only")
    publish_elsewhere(w, UPSTREAM)
    for rel, text in A_WORK.items():
        write(w.records / rel, text)
    code, said = hands_off(w, capsys)
    assert code == 0, said
    assert clean_checkouts() == [{*A_WORK, ".githooks/pre-commit", ".githooks/reads", "library/parts/one.md"}]
    at, *found = log.read_text(encoding="utf-8").splitlines()[-1].split(" ")
    assert os.path.dirname(at) == os.path.realpath(slow_disk) and found == ["library/parts/one.md"]  # it ran there too


def test_a_landing_looks_only_where_it_writes_and_still_finds_what_stands_above(library, monkeypatch):
    """A status of the whole checkout reads every file to answer for the few a landing writes. Asked about those few alone, git
    says nothing of what stands in place of a folder above one, and the landing would write over it."""
    w, at, trace = library, library.records / "projects", library.root / "trace"
    above = {"a file": "untracked", "a link": "untracked", "ignored": "ignored", "staged": "staged", "a repository": "untracked"}
    publish_elsewhere(w, {f"projects/{name}/notes.md": "new\n" for name in above})
    write(at / "a file", "B's own\n")
    (at / "a link").symlink_to("alpha")
    write(w.records / ".git/info/exclude", "ignored/\n")
    write(at / "ignored/notes.md", "B's own\n")
    write(at / "staged", "B's own\n")
    git(w.records, "add", "projects/staged")
    (at / "staged").unlink()
    (at / "staged").mkdir()
    monkeypatch.setenv("GIT_TRACE2_EVENT", str(trace))
    landed, why = worktree.land(str(w.records))
    monkeypatch.delenv("GIT_TRACE2_EVENT")
    assert not landed and all((f"projects/{name} ({what})" in why) == (name != "a repository") for name, what in above.items()), why
    events = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    asked = {e["sid"] for e in events if e["event"] == "cmd_name" and e["name"] == "status"}
    looked = sum(int(e["value"]) for e in events if e["event"] == "data" and e["sid"] in asked and e["key"] in
                 ("refresh/sum_lstat", "preload/sum_lstat", "paths-visited"))
    assert asked and looked < len(LIBRARY) / 2, looked
    git(w.records, "init", "-q", "projects/a repository")
    landed, why = worktree.land(str(w.records))
    assert not landed and "projects/a repository (untracked)" in why, why


# --- The close: completed, claimed work is committed when a claim is released -------------------------------------------

def test_a_close_refused_by_a_hook_keeps_the_claim_and_the_work(world, capsys):
    w = world
    hook = w.records / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    assert cli.main(["--session", "A", "claim", f"{w.records}/projects/alpha", "--project", "alpha"]) == 0
    for rel, text in A_WORK.items():
        write(w.records / rel, text)
    before = git(w.records, "rev-parse", "HEAD")
    assert cli.main(["--session", "A", "release"]) == 1
    assert "NOT committed" in capsys.readouterr().err
    assert board.load("A").claims and git(w.records, "rev-parse", "HEAD") == before
    assert git(w.records, "diff", "--cached", "--name-only") == ""  # the new file is not left half-added
    assert all((w.records / rel).read_text(encoding="utf-8") == text for rel, text in A_WORK.items())
    assert checkout.journal(str(w.records / "projects/alpha/decisions.md"))  # and the release kept a snapshot first
