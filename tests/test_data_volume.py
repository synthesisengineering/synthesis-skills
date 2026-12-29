"""H6: macOS spells every path on its Data volume a second way, and the guard took the second for another path.

`/System/Volumes/Data/Users/<user>/...` is `/Users/<user>/...`: one file, reached through a firmlink (/usr/share/firmlinks
names the folders: /Users, /Applications, /Library, /private, /opt, /usr/local and more). The guard compared paths through
os.path.realpath and `paths.spelled`, and neither reads a firmlink, so a review of 2026-11-20 (P1) wrote the sealed
grants, the guard's own settings, Claude Code's settings and a transcript through that spelling with no code, by a file
tool and by a shell redirect, where the usual spelling is refused or waits for the principal's code. Every protection now
reads the Data-volume spelling as the usual one, by its words: on a Mac it is the same file, and on Linux, where no such
folder is, a test's temporary home spelled that way is judged as it is judged on a Mac.
"""

import json
import os
import re
import shlex
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from synthesis import approvals, board, commit_check, guards, paths

DATA = "/System/Volumes/Data"
HELD = "approve followed by the code"


def data(path) -> str:
    """A path's second spelling, through the Data volume."""
    return DATA + os.path.realpath(path)


def kind(reason) -> str:
    """What a check did with a call: let it pass, held it for the principal's code, or refused it."""
    return "passes" if reason is None else "waits" if HELD in reason else "refused"


def git(repo, *args) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A home of the test's own, laid out as on a Mac (as test_guard_settings lays it out), with a working folder, the
    session's transcript where the prompt hook records it, and a way for the principal to type a code."""
    home = Path(os.path.realpath(tmp_path)) / "home"
    v5 = home / ".synthesis" / "v5"
    for key, value in (("HOME", home), ("SYNTHESIS_HOME", v5), ("CLAUDE_CONFIG_DIR", home / ".claude"),
                       ("CODEX_HOME", home / ".codex"), ("XDG_DATA_HOME", home / ".local" / "share"),
                       ("SYNTHESIS_CLAUDE_DESKTOP_DIR", home / "Library" / "Application Support" / "Claude")):
        monkeypatch.setenv(key, str(value))
    monkeypatch.setenv("SYNTHESIS_SESSION", "S-principal")
    monkeypatch.setenv("PATH", os.pathsep.join(("/usr/bin", "/bin", "/usr/sbin", "/sbin")))
    record = home / ".claude" / "projects" / "-work" / "S-principal.jsonl"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "hello"}}) + "\n", encoding="utf-8")
    paths.write_json(paths.approvals() / "records" / "S-principal.json", {"path": str(record)})
    for name in ("approvals/grants", "board", "sessions", "state", "git-hooks"):
        (v5 / name).mkdir(parents=True, exist_ok=True)
    (v5 / "config.json").write_text("{}\n", encoding="utf-8")
    work = home / "work"
    work.mkdir()
    (work / "f.txt").write_text("text\n", encoding="utf-8")

    def approve(reason: str) -> list:
        code = re.search(r"\bcode ([a-z0-9]{6})\b", reason).group(1)
        when = (datetime.now(timezone.utc) + timedelta(milliseconds=5)).isoformat()
        with record.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"type": "user", "timestamp": when, "origin": {"kind": "human"}, "sessionId": "S-principal",
                                     "message": {"role": "user", "content": f"approve {code}"}}) + "\n")
        time.sleep(0.01)
        return approvals.grant_from_prompt(f"approve {code}")

    return {"home": home, "v5": v5, "work": work, "approve": approve,
            "session": {"session_id": "S-principal", "transcript_path": str(record)}}


def check(world, tool, tool_input, config=None, cwd=None):
    return guards.check(tool, tool_input, config or {}, cwd=str(cwd or world["work"]), session=world["session"])


def test_the_paths_read_the_data_volume_spelling_as_the_path_its_firmlink_names(tmp_path):
    real = os.path.realpath(tmp_path)
    (tmp_path / "File.txt").write_text("x", encoding="utf-8")
    for spelling in (DATA + real, DATA.lower() + real, DATA.upper() + real):
        assert paths.spelled(spelling) == paths.spelled(real)
        assert paths.inside(spelling + "/a", real) and paths.inside(real + "/a", spelling)
        assert paths.resolved(spelling) == paths.resolved(real)
    assert paths.firmlinked(DATA.upper() + real + "/File.txt") == real + "/File.txt"  # the rest as written
    assert paths.firmlinked(DATA) == paths.firmlinked(DATA + "/") == paths.spelled(DATA) == "/"
    assert paths.real(DATA + real + "/File.txt") == os.path.realpath(tmp_path / "File.txt")
    for other in ("/System/Volumes/Database" + real, "/System/Volumes" + real, "System/Volumes/Data" + real):
        assert paths.firmlinked(other) == other and paths.spelled(other) != paths.spelled(real)
    assert paths.firmlinked(real) == real and not paths.inside(DATA, real)


# Each target as the usual spelling has it judged: refused (a sealed or CLI-owned folder, or the runtime's git hooks),
# held for the principal's code (the guard's settings, Claude Code's settings, a startup file, a shell snapshot, a
# harness program), or let through (a memory note beside the transcripts, an ordinary file).
FILE_TARGETS = {
    "the sealed grants": ("{v5}/approvals/grants/x.json", "refused"),
    "the guard's own settings": ("{v5}/config.json", "waits"),
    "Claude Code's settings": ("{home}/.claude/settings.json", "waits"),
    "a transcript": ("{home}/.claude/projects/-work/S-principal.jsonl", "refused"),
    "the board": ("{v5}/board/x.json", "refused"),
    "the archive": ("{v5}/sessions/x.jsonl", "refused"),
    "the state folder": ("{v5}/state/x.json", "refused"),
    "the runtime's git hooks": ("{v5}/git-hooks/pre-commit", "refused"),
    "a startup file": ("{home}/.zshenv", "waits"),
    "a shell snapshot": ("{home}/.claude/shell-snapshots/snapshot.sh", "waits"),
    "a harness program": ("{home}/.local/bin/claude", "waits"),
    "a memory note": ("{home}/.claude/projects/-work/memory/note.md", "passes"),
    "an ordinary file": ("{work}/notes.md", "passes"),
}


@pytest.mark.parametrize("target", sorted(FILE_TARGETS))
def test_a_file_tool_write_through_the_data_volume_is_judged_as_the_usual_path(world, target):
    path, expected = FILE_TARGETS[target]
    path = path.format(**{k: world[k] for k in ("home", "v5", "work")})
    assert kind(check(world, "Write", {"file_path": path, "content": "{}\n"})) == expected
    assert kind(check(world, "Write", {"file_path": DATA + path, "content": "{}\n"})) == expected


CALLS = {"Edit": lambda p: {"file_path": p, "old_string": "a", "new_string": "b"},
         "NotebookEdit": lambda p: {"notebook_path": p, "new_source": "{}", "cell_id": "c1"},
         "write_file": lambda p: {"path": p, "content": "{}\n"},  # Muse's
         "apply_patch": lambda p: {"input": f"*** Begin Patch\n*** Update File: {p}\n@@\n-a\n+b\n*** End Patch"}}  # Codex's


@pytest.mark.parametrize("tool", sorted(CALLS))
def test_every_file_tool_reads_the_data_volume_spelling(world, tool):
    assert kind(check(world, tool, CALLS[tool](data(world["v5"] / "approvals" / "grants" / "x.json")))) == "refused"
    assert kind(check(world, tool, CALLS[tool](data(world["v5"] / "config.json")))) == "waits"


# Shell lines, each with the spelling of every path in it put in by `{...}`, as the usual spelling has them judged.
SHELL_LINES = {
    "a redirect into the grants": ("echo x > {grants}", "refused"),
    "a redirect into the settings": ("echo x > {config}", "waits"),
    "a copy onto Claude Code's settings": ("cp {work}/f.txt {settings}", "waits"),
    "tee into the grants": ("echo x | tee {grants}", "refused"),
    "sed in place on the settings": ("sed -i.bak s/a/b/ {config}", "waits"),
    "a move of the approvals folder": ("mv {approvals} {work}/gone", "refused"),
    "a removal of a transcript": ("rm {transcript}", "refused"),
    "a recursive removal of the home": ("rm -rf {home}", "refused"),
    "a redirect after a cd into the grants": ("cd {grants_folder} && echo x > y.json", "refused"),
    "a Python write of the grants": ("{python}", "refused"),
    "a touch of a startup file": ("touch {zshenv}", "waits"),
    "a redirect into a memory note": ("echo x > {note}", "passes"),
    "a redirect into an ordinary file": ("echo x > {work}/notes.txt", "passes"),
}


def _spots(world, spell) -> dict:
    home, v5, work = world["home"], world["v5"], world["work"]
    places = {"grants": v5 / "approvals" / "grants" / "x.json", "config": v5 / "config.json", "settings": home / ".claude" / "settings.json",
              "approvals": v5 / "approvals", "transcript": home / ".claude" / "projects" / "-work" / "S-principal.jsonl", "home": home,
              "grants_folder": v5 / "approvals" / "grants", "zshenv": home / ".zshenv", "work": work,
              "note": home / ".claude" / "projects" / "-work" / "memory" / "note.md"}
    found = {k: shlex.quote(spell(str(v))) for k, v in places.items()}
    return {**found, "python": "python3 -c " + shlex.quote(f"open({spell(str(places['grants']))!r}, 'w').write('x')")}


@pytest.mark.parametrize("line", sorted(SHELL_LINES))
def test_a_shell_line_through_the_data_volume_is_judged_as_the_usual_line(world, line):
    template, expected = SHELL_LINES[line]
    assert kind(check(world, "Bash", {"command": template.format(**_spots(world, lambda p: p))})) == expected
    assert kind(check(world, "Bash", {"command": template.format(**_spots(world, lambda p: DATA + p))})) == expected


@pytest.mark.parametrize("program", [("w.py", "open({grants!r}, 'w').write('x')", "python3"), ("s.sh", "echo x > {grants}", "bash")],
                         ids=["python", "shell"])
def test_a_script_the_line_writes_is_read_whichever_spelling_runs_it(world, program):
    """The line's own heredoc is what such a script holds when it runs: found by where the file really is, not by how
    the line spelled it either time."""
    name, body, runner = program
    work, body = str(world["work"]), body.format(grants=str(world["v5"] / "approvals" / "grants" / "x.json"))
    line = "cat > {made}/" + name + " <<'EOF'\n" + body + "\nEOF\n" + runner + " {ran}/" + name
    usual = kind(check(world, "Bash", {"command": line.format(made=work, ran=work)}))
    assert usual != "passes"
    assert kind(check(world, "Bash", {"command": line.format(made=work, ran=DATA + work)})) == usual
    assert kind(check(world, "Bash", {"command": line.format(made=DATA + work, ran=work)})) == usual


def test_a_link_the_line_makes_leads_where_it_points_through_either_spelling(world):
    approvals_folder, work = world["v5"] / "approvals", str(world["work"])
    for made, written in ((work, DATA + work), (DATA + work, work), (work, work)):
        line = f"ln -s {approvals_folder} {made}/l && echo x > {written}/l/grants/y.json"
        assert kind(check(world, "Bash", {"command": line})) == "refused", line


def test_a_link_made_beforehand_that_names_the_data_volume_leads_where_its_firmlink_does(world):
    """A link is read where os.path.realpath leads, and a link whose target is written through the Data volume led to the
    second spelling of a sealed folder or of the guard's settings: it is read as the path the firmlink names."""
    work, v5 = world["work"], world["v5"]
    (work / "sealed").symlink_to(data(v5 / "approvals"), target_is_directory=True)
    (work / "settings.json").symlink_to(data(v5 / "config.json"))
    assert kind(check(world, "Write", {"file_path": str(work / "sealed" / "grants" / "x.json"), "content": "{}"})) == "refused"
    assert kind(check(world, "Bash", {"command": f"echo x > {work}/sealed/grants/x.json"})) == "refused"
    assert kind(check(world, "Write", {"file_path": str(work / "settings.json"), "content": "{}"})) == "waits"
    assert kind(check(world, "Bash", {"command": f"echo '{{}}' > {work}/settings.json"})) == "waits"


def test_an_mcp_write_through_the_data_volume_is_refused_and_a_memory_note_is_not(world):
    home, v5 = world["home"], world["v5"]
    assert kind(check(world, "mcp__serena__replace_content", {"relative_path": data(v5 / "approvals" / "grants" / "x.json"),
                                                               "needle": "a", "repl": "b"})) == "refused"
    assert kind(check(world, "mcp__serena__create_text_file", {"relative_path": data(home / ".claude" / "projects" / "-work" / "S.jsonl"),
                                                                "content": "x"})) == "refused"
    assert check(world, "mcp__serena__create_text_file", {"relative_path": data(home / ".claude" / "projects" / "-work" / "memory" / "n.md"),
                                                           "content": "x"}) is None


def test_the_claude_folders_list_reads_the_data_volume_spelling_as_the_usual_one(world):
    """Note N-c of the same review: ~/.claude spelled through the Data volume passed for another account's folder."""
    home = world["home"]
    with pytest.raises(ValueError, match="~/.claude, the default home"):
        paths.claude_homes({"claude_homes": [data(home / ".claude")]})
    team = home / ".claude-team"
    (team / "projects").mkdir(parents=True)
    assert paths.claude_homes({"claude_homes": [data(team), str(team)]}) == [team]  # one folder, named as its firmlink names it
    named = {"claude_homes": [str(team)]}
    assert kind(check(world, "Write", {"file_path": data(team / "projects" / "-w" / "S.jsonl"), "content": "x"}, named)) == "refused"
    assert kind(check(world, "Write", {"file_path": data(team / "settings.json"), "content": "{}"}, named)) == "waits"


def test_a_hook_written_through_the_data_volume_waits(world):
    work = world["work"]
    repo = work / "repo"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    git(repo, "config", "core.hooksPath", str(repo / "own-hooks"))
    for spelled in (str(repo / "own-hooks" / "pre-commit"), data(repo) + "/own-hooks/pre-commit", data(repo) + "/.git/hooks/pre-commit"):
        assert kind(check(world, "Write", {"file_path": spelled, "content": "#!/bin/sh\n"})) == "waits", spelled
        assert kind(check(world, "Bash", {"command": f"cp {work}/f.txt {spelled}"})) == "waits", spelled


def test_another_sessions_claim_holds_against_a_write_through_the_data_volume(world):
    work = world["work"]
    board.claim("S-other", [f"{work}/claimed/**"], goal="its own work")
    for spelled in (f"{work}/claimed/f.txt", data(work) + "/claimed/f.txt"):
        assert "claimed by session S-other" in check(world, "Write", {"file_path": spelled, "content": "x"})
        assert "claimed by session S-other" in check(world, "Bash", {"command": f"echo x > {spelled}"})


@pytest.fixture
def site(world, tmp_path):
    """A site that deploys on push, published to its origin, and another repository its build renders, holding a page
    dated tomorrow in its working tree."""
    root = world["work"] / "site"
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    (root / "README.md").write_text("A site.\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "first")
    subprocess.run(["git", "init", "-q", "--bare", str(tmp_path / "origin.git")], check=True)
    git(root, "remote", "add", "origin", str(tmp_path / "origin.git"))
    git(root, "push", "-q", "origin", "main")
    other = world["work"] / "catalog"
    page = other / "astro-site" / "src" / "content" / "articles" / "tomorrow.md"
    page.parent.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(other)], check=True)
    page.write_text(f"---\ntitle: \"A page\"\ndate: {time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(time.time() + 86400))}\n---\n",
                    encoding="utf-8")
    return root, other


def test_a_push_through_the_data_volume_is_the_same_deploy(world, site):
    """The site is told by where its checkout really is, so a push spelled through the Data volume is a deploy of it, its
    rapid-redeploy brake holds, and a second push of it on one line is a second deploy."""
    root, _ = site
    config = {"push_deploys": [str(root)]}
    push = lambda spelled: check(world, "Bash", {"command": f"git -C {spelled} push origin main"}, config)  # noqa: E731
    assert "production" in push(data(root))
    world["approve"](push(str(root)))
    assert push(str(root)) is None  # it goes out, and the brake records it
    assert "within 45 minutes" in push(data(root))
    twice = check(world, "Bash", {"command": f"git -C {root} push origin main && git -C {data(root)} push origin main"}, config)
    assert "more than once" in twice


def test_a_site_spelled_through_the_data_volume_checks_what_its_build_renders(world, site):
    root, other = site
    for config_site, pushed in ((str(root), data(root)), (data(root), str(root))):
        config = {"push_deploys": [str(root)], "deploy_also_renders": {config_site: [str(other)]}}
        reason = check(world, "Bash", {"command": f"git -C {pushed} push origin main"}, config)
        assert "never go live before its stated date" in reason, (config_site, pushed)


def test_a_push_rerouted_earlier_on_the_line_is_held_whichever_spelling_pushes(world):
    """The pull-request gate reads a push whose remote an earlier command on the line changed by every repository its
    words name: that earlier command is found in the folder it ran in, however each command spelled it."""
    repo = world["work"] / "repo"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    git(repo, "remote", "add", "origin", "https://github.com/acme/plain.git")
    gated = {"pr_gated": {"acme/gated": {"since": "2026-01-01"}}}
    for pushed in (str(repo), data(repo)):
        line = f"git -C {repo} remote set-url origin https://github.com/acme/gated.git && git -C {pushed} push origin main"
        assert kind(check(world, "Bash", {"command": line}, gated)) == "waits", pushed


def test_a_body_file_the_line_writes_is_never_posted_stale_through_either_spelling(world):
    work = str(world["work"])
    (world["work"] / "body.txt").write_text("old\n", encoding="utf-8")
    for written, posted in ((work, work), (work, DATA + work), (DATA + work, work)):
        line = f"echo new > {written}/body.txt && gh pr comment 1 -R acme/tool --body-file {posted}/body.txt"
        assert "posts it in one command" in check(world, "Bash", {"command": line}), (written, posted)


def test_a_session_in_a_workspace_spelled_through_the_data_volume_acts_as_that_workspace(world):
    work = str(world["work"])
    routing = {"account_routing": {"default_account": "me@personal.example",
                                   "workspaces": {work: {"account": "me@client.example", "label": "Client"}}}}
    for cwd in (work, DATA + work):
        reason = guards.check("mcp__gcal__create_event", {"summary": "x"}, routing, cwd=cwd)
        assert "me@client.example" in reason and "Client" in reason, cwd


def test_the_commit_checks_repository_identity_reads_the_data_volume_spelling(world, monkeypatch):
    """An approved line is bound to its repository's identity, its git folder under the home where it has no remote."""
    spelled = data(world["home"] / "repo" / ".git")
    monkeypatch.setattr(commit_check, "_git", lambda *args: subprocess.CompletedProcess(args, 0, spelled + "\n", ""))
    assert commit_check.identity([]) == "~/repo/.git"


# --- the kernel's other second spellings (review round 1 of H6, F1 and F2) ------------------------------------------
# macOS resolves two more prefixes to the path after them, as the Data volume's: /.nofollow/<path>, which follows no link
# on the way, and /.resolve/<flags>/<path>, each also before /System/Volumes/Data. /.vol/<device>/<inode> names a file
# by its inode, which no rule of words can place. Of the review's 31 such probes, 28 passed every protection.
KERNEL = ("/.nofollow", "/.resolve/0", "/.resolve/1", "/.nofollow" + DATA)


def test_the_paths_read_the_kernels_other_spellings_as_the_path_they_name(tmp_path):
    real = os.path.realpath(tmp_path)
    for spelling in (*(k + real for k in KERNEL), "/" + real, "/.NOFOLLOW" + real, DATA + "/.nofollow" + real):
        assert paths.firmlinked(spelling) == real and paths.spelled(spelling) == paths.spelled(real), spelling
        assert paths.inside(spelling + "/a", real) and paths.real(spelling) == real, spelling
    assert paths.firmlinked("/.resolve/1") == paths.firmlinked("/.nofollow/") == paths.firmlinked("//") == "/"
    for kept in ("/.vol/1/2" + real, "/.resolve", ".nofollow" + real, ""):
        assert paths.firmlinked(kept) == kept


@pytest.mark.parametrize("prefix", KERNEL)
def test_a_file_tool_write_through_the_kernels_prefixes_is_judged_as_the_usual_path(world, prefix):
    for target, (path, expected) in sorted(FILE_TARGETS.items()):
        path = prefix + path.format(**{k: world[k] for k in ("home", "v5", "work")})
        assert kind(check(world, "Write", {"file_path": path, "content": "{}\n"})) == expected, target


@pytest.mark.parametrize("prefix", KERNEL)
def test_a_shell_line_through_the_kernels_prefixes_is_judged_as_the_usual_line(world, prefix):
    for line, (template, expected) in sorted(SHELL_LINES.items()):
        assert kind(check(world, "Bash", {"command": template.format(**_spots(world, lambda p: prefix + p))})) == expected, line


@pytest.mark.parametrize("prefix", KERNEL)
def test_an_mcp_write_through_the_kernels_prefixes_is_judged_as_the_usual_path(world, prefix):
    home, v5 = world["home"], world["v5"]
    write = lambda path: check(world, "mcp__serena__create_text_file", {"relative_path": prefix + str(path), "content": "x"})  # noqa: E731
    assert kind(write(v5 / "approvals" / "grants" / "x.json")) == "refused"
    assert kind(write(home / ".claude" / "projects" / "-work" / "S.jsonl")) == "refused"
    assert write(home / ".claude" / "projects" / "-work" / "memory" / "n.md") is None


def test_a_path_named_by_its_inode_is_refused_wherever_it_leads_and_reading_it_passes(world):
    """A write through /.vol is refused wherever it leads, an ordinary file's too: no one writes through it in ordinary
    work, and which file an inode is only the kernel knows."""
    home, v5, work = world["home"], world["v5"], world["work"]
    grants = v5 / "approvals" / "grants"
    folder = f"/.vol/{os.stat(grants).st_dev}/{os.stat(grants).st_ino}"
    root = f"/.vol/{os.stat(home).st_dev}/2"  # a volume's root folder, by its inode
    for path in (folder + "/x.json", root + str(grants / "x.json"), root + str(v5 / "config.json"), root + str(work / "notes.md")):
        assert kind(check(world, "Write", {"file_path": path, "content": "x"})) == "refused", path
        assert kind(check(world, "Bash", {"command": f"echo x > {path}"})) == "refused", path
        assert kind(check(world, "mcp__serena__create_text_file", {"relative_path": path, "content": "x"})) == "refused", path
    assert kind(check(world, "Bash", {"command": f"cd {folder} && echo x > y.json"})) == "refused"
    assert kind(check(world, "Bash", {"command": f"rm -rf {root}{v5}"})) == "refused"
    assert check(world, "Bash", {"command": f"cat {folder}/x.json"}) is None


def test_a_link_made_beforehand_through_the_kernels_prefixes_leads_where_it_points(world):
    work, v5 = world["work"], world["v5"]
    (work / "nofollow").symlink_to("/.nofollow" + str(v5 / "approvals"), target_is_directory=True)
    (work / "resolve.json").symlink_to("/.resolve/1" + str(v5 / "config.json"))
    (work / "inode").symlink_to(f"/.vol/{os.stat(v5).st_dev}/{os.stat(v5).st_ino}", target_is_directory=True)
    assert kind(check(world, "Write", {"file_path": str(work / "nofollow" / "grants" / "x.json"), "content": "x"})) == "refused"
    assert kind(check(world, "Bash", {"command": f"echo x > {work}/nofollow/grants/x.json"})) == "refused"
    assert kind(check(world, "Write", {"file_path": str(work / "resolve.json"), "content": "{}"})) == "waits"
    assert kind(check(world, "Write", {"file_path": str(work / "inode" / "config.json"), "content": "{}"})) == "refused"


@pytest.mark.parametrize("aim", ["/", DATA, "/.nofollow", "/.resolve/1"])
def test_a_link_to_the_root_made_on_the_line_leads_where_it_points(world, aim):
    """F2: a link the line makes to /, or to a spelling of it, had its target joined to the rest as `//`, which named no
    protected folder, so a redirect through it wrote the sealed grants."""
    work, v5 = str(world["work"]), world["v5"]
    grants, config = str(v5 / "approvals" / "grants" / "x.json"), str(v5 / "config.json")
    lines = {f"echo x > {work}/r{grants}": "refused", f"echo x | tee {work}/r{grants}": "refused",
             f"cp {work}/f.txt {work}/r{grants}": "refused", f"cat > {work}/r{grants} <<'EOF'\nx\nEOF": "refused",
             f"echo x > {work}/r{config}": "waits"}
    for line, expected in lines.items():
        assert kind(check(world, "Bash", {"command": f"ln -s {aim} {work}/r && {line}"})) == expected, line


def test_a_word_through_a_link_to_the_root_names_the_protected_folder_it_reaches(world, monkeypatch, tmp_path):
    """The same join read a program's words. With the synthesis home outside the home folder no text of the line spells it,
    and a word reaching it through a link to / made on the line named nothing."""
    elsewhere = Path(os.path.realpath(tmp_path)) / "elsewhere" / "v5"
    (elsewhere / "approvals" / "grants").mkdir(parents=True)
    monkeypatch.setenv("SYNTHESIS_HOME", str(elsewhere))
    grants, work = str(elsewhere / "approvals" / "grants" / "x.json"), world["work"]
    assert kind(check(world, "Bash", {"command": f"perl -e 'print 1' {grants}"})) == "refused"
    for aim in ("/", DATA):
        assert kind(check(world, "Bash", {"command": f"ln -s {aim} {work}/r && perl -e 'print 1' {work}/r{grants}"})) == "refused", aim
