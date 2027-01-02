"""R3: protection. Sends and deploys need a single-use approval of the exact thing."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from synthesis import approvals, guards

SLACK = "mcp__slack__slack_send_message"
MESSAGE = {"channel_id": "C1", "message": "The release is out."}


def _code(reason):
    return re.search(r'code ([a-z0-9]{6})', reason).group(1)


def test_send_is_blocked_until_the_principal_types_its_code_and_then_allowed_once(principal):
    reason = guards.check(SLACK, MESSAGE, {})
    assert "approval" in reason
    assert principal(reason, "yes, approve {code}") == [f"{SLACK}: C1 The release is out."]
    assert guards.check(SLACK, {**MESSAGE, "message": "The release is out!"}, {}) is not None
    assert guards.check(SLACK, MESSAGE, {}) is None
    assert guards.check(SLACK, MESSAGE, {}) is not None  # spent


def test_an_unknown_or_agent_invented_code_grants_nothing():
    guards.check(SLACK, MESSAGE, {})
    assert approvals.grant_from_prompt("approve abcdef") == []
    assert guards.check(SLACK, MESSAGE, {}) is not None


def test_the_cli_offers_no_way_to_approve():
    from synthesis import cli
    assert "approve" not in cli.parser().format_help().replace("approvals", "")


def test_expired_approval_does_not_open_the_gate(monkeypatch, principal):
    principal(guards.check(SLACK, MESSAGE, {}))
    monkeypatch.setattr(approvals, "START_SECONDS", -1)
    assert guards.check(SLACK, MESSAGE, {}) is not None


def test_forbidden_phrase_blocks_even_an_approved_message():
    config = {"forbidden_phrases": [{"name": "no-apology", "pattern": r"\bsorry\b", "why": "never apologize"}]}
    text = {"channel_id": "C1", "message": "Sorry for the delay."}
    assert "no-apology" in guards.check(SLACK, text, config)


@pytest.mark.parametrize("tool", ["mcp__workspace-mcp__send_gmail_message", "mcp__workspace_mcp__draft_gmail_message",
                                  "mcp__d01c6c5a__reply", "mcp__apple-mail__send_email"])
def test_every_client_spelling_of_a_send_tool_is_guarded(tool):
    assert guards.is_send_tool(tool, {})


@pytest.mark.parametrize("tool", ["mcp__slack__slack_read_channel", "Read", "mcp__gmail__search_threads"])
def test_reads_are_never_guarded(tool):
    assert guards.check(tool, {"query": "x"}, {}) is None


def test_shell_hook_resolves_protected_directories_when_the_command_needs_them(tmp_path, monkeypatch):
    from synthesis import guards, paths

    archive = str(paths.codex_home() / "archived_sessions")
    resolved = []
    real = guards._real

    def observe(path):
        if path == archive:
            resolved.append(path)
        return real(path)

    monkeypatch.setattr(guards, "_real", observe)
    assert guards.check("Bash", {"command": "ls -la && git status"}, {}, cwd=str(tmp_path)) is None
    assert not resolved
    assert guards.check("Bash", {"command": r"find . -execdir ls \;"}, {}, cwd=str(tmp_path)) is None
    assert resolved


def test_deploy_needs_approval_of_that_exact_command(principal):
    command = "cd ~/site && bash build.sh && wrangler pages deploy dist --project-name=site"
    reason = guards.check("Bash", {"command": command}, {})
    assert "production" in reason
    principal(reason)
    assert guards.check("Bash", {"command": command}, {}) is None
    assert guards.check("Bash", {"command": command}, {}) is not None


def test_push_to_a_repo_that_deploys_on_push_counts_as_a_deploy(tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    config = {"push_deploys": [str(site)]}
    assert guards.check("Bash", {"command": f"git -C {site} push origin main"}, config) is not None
    assert guards.check("Bash", {"command": f"git -C {tmp_path} push origin main"}, config) is None


def test_a_deploy_inside_a_script_the_command_runs_needs_approval(tmp_path):
    """2026-10-30: `bash scripts/publish-site.sh` published a site; the wrangler call was inside the script."""
    (tmp_path / "scripts").mkdir()
    publish = tmp_path / "scripts" / "publish-site.sh"
    publish.write_text('#!/bin/bash\nset -eu\nSITE_ROOT="$(cd "$(dirname "$0")/.." && pwd)"\nbash build.sh\n'
                       'npx wrangler pages deploy "$SITE_ROOT" --project-name=tool --branch=main\n')
    publish.chmod(0o755)
    (tmp_path / "build.sh").write_text("#!/bin/bash\nnpx astro build\nnpx wrangler deploy --dry-run --outdir out\n")
    (tmp_path / "wrapper.sh").write_text("#!/bin/sh\nexec bash scripts/publish-site.sh \"$@\"\n")
    for command in ("bash scripts/publish-site.sh", "./scripts/publish-site.sh", "sh -e wrapper.sh",
                    f"cd {tmp_path} && bash -o pipefail scripts/publish-site.sh"):
        assert "production" in guards.check("Bash", {"command": command}, {}, cwd=str(tmp_path)), command
    for command in ("bash build.sh", "bash missing.sh", "bash -c 'echo hi'", "./build.sh"):
        assert guards.check("Bash", {"command": command}, {}, cwd=str(tmp_path)) is None, command


@pytest.mark.parametrize("command", ["npx wrangler deploy --dry-run", "npm publish --dry-run",
                                     "npx wrangler pages deploy dist --dry-run", "gh release create --help"])
def test_a_dry_run_or_help_publishes_nothing(command):
    assert guards.check("Bash", {"command": command}, {}) is None


def test_a_short_h_still_deploys():
    """2026-11-02: `--help` publishes nothing; a short `-h` stays held, as some deploy tools read it otherwise."""
    assert "approve" in guards.check("Bash", {"command": "gh release create v1.0.0 -h"}, {})


HELD_LIKE_NPX = "This publishes to production. Show the principal this exact command and ask them to type approve "


@pytest.mark.parametrize("command", [
    "node node_modules/wrangler/bin/wrangler.js pages deploy dist --project-name=site --branch=main",  # the one that ran
    "node ./node_modules/wrangler/bin/wrangler.js deploy",
    "node --no-warnings node_modules/wrangler/bin/wrangler.js pages deploy dist",
    "bun node_modules/wrangler/wrangler-dist/cli.js pages deploy dist",           # the package it sits in
    "node node_modules/@cloudflare/wrangler/bin/run.js pages deploy dist",        # scoped: the name after the scope
    "node node_modules/.bin/wrangler pages deploy dist",                         # a .bin shim
    "node tools/wrangler.mjs pages deploy dist",                                 # the basename, its extension dropped
    "deno run -A node_modules/wrangler/bin/wrangler.js pages deploy dist",
    "node node_modules/netlify-cli/bin/run.js deploy --prod",                    # netlify-cli runs netlify
    "node node_modules/firebase-tools/lib/bin/firebase.js deploy",               # firebase-tools runs firebase
    "node /usr/local/lib/node_modules/npm/bin/npm-cli.js publish",               # npm's own npm-cli.js runs npm
    "node node_modules/vercel/dist/index.js --prod",
    "python3 venv/bin/twine upload dist/x.tar.gz",
])
def test_an_interpreter_running_a_deploy_clis_own_script_is_held_as_npx_is(command, tmp_path):
    """2026-11-16: a production deploy ran without its approval as `node node_modules/wrangler/bin/wrangler.js pages
    deploy dist ...`. The guard read an interpreter's script from the start of its path, so no deploy pattern matched;
    `npx wrangler`, `./node_modules/.bin/wrangler` and bare `wrangler` were held. A deploy CLI's own entry script, run
    by an interpreter, is now read by the names it answers to, and held with the same words as `npx wrangler`."""
    assert (guards.check("Bash", {"command": "npx wrangler pages deploy dist"}, {}, cwd=str(tmp_path)) or "").startswith(HELD_LIKE_NPX)
    assert (guards.check("Bash", {"command": command}, {}, cwd=str(tmp_path)) or "").startswith(HELD_LIKE_NPX), command


@pytest.mark.parametrize("command", [
    "node scripts/build.mjs",
    "node node_modules/wrangler/bin/wrangler.js pages deployment list",
    "node node_modules/wrangler/bin/wrangler.js pages deploy dist --dry-run",
    "node node_modules/.bin/astro build",
    "node node_modules/firebase-tools/lib/bin/firebase.js emulators:start",
    "node node_modules/npm/bin/npm-cli.js install",
    "node node_modules/netlify-cli/bin/run.js deploy",                           # a draft deploy: no --prod
    "python3 venv/bin/twine check dist/x.tar.gz",
])
def test_an_interpreter_running_a_clis_script_for_anything_but_a_deploy_stays_free(command, tmp_path):
    assert guards.check("Bash", {"command": command}, {}, cwd=str(tmp_path)) is None, command


def test_a_renamed_copy_of_a_deploy_cli_is_on_the_open_list():
    """The guard knows a CLI's script by its package, a .bin shim and its basename; a copy under another name is not
    read as the CLI, and the open list says so."""
    found = (Path(__file__).resolve().parents[1] / "docs" / "runtime-integration.md").read_text(encoding="utf-8")
    found = found.split("\n### What remains open\n")[1]
    found = " ".join(found.split("\n### ")[0].split())
    for words in ("A deploy CLI copied or linked under another name", "node_modules/wrangler/bin/wrangler.js"):
        assert words in found, words


def test_the_desktop_apps_terminal_tab_is_guarded_like_bash(tmp_path):
    """2026-10-30: commands typed into the Claude desktop app's terminal tab passed every shell guard."""
    tab = "mcp__terminal__run_in_terminal"
    assert "protected" in guards.check(tab, {"command": "rm -rf ~"}, {})
    assert "production" in guards.check(tab, {"command": "npx wrangler pages deploy dist"}, {})
    (tmp_path / "publish.sh").write_text("#!/bin/sh\nnpm publish --access public\n")
    assert "production" in guards.check(tab, {"command": "sh publish.sh", "cwd": str(tmp_path)}, {}, cwd="/")
    assert "no sandbox confines" in guards.check(tab, {"command": "ls -la"}, {})  # it runs outside every sandbox (ruling 2)
    assert guards.guarded(tab, {"command": "ls"})


def test_a_push_or_merge_to_a_repository_that_publishes_needs_approval(tmp_path):
    """2026-10-30: a merge on the Homebrew tap published a formula before its release existed."""
    tap = tmp_path / "tap"
    subprocess.run(["git", "init", "-q", str(tap)], check=True)
    subprocess.run(["git", "-C", str(tap), "remote", "add", "origin", "https://github.com/acme/homebrew-tap.git"], check=True)
    (tap / "Formula").mkdir()
    (tap / "Formula" / "tool.rb").write_text("class Tool < Formula\nend\n")
    subprocess.run(["git", "-C", str(tap), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tap), "-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "core.hooksPath=/dev/null",
                    "commit", "-qm", "formula"], check=True)
    config = {"deploy_remotes": ["acme/homebrew-tap"]}
    assert "production" in guards.check("Bash", {"command": f"git -C {tap} push origin main"}, config)
    assert "production" in guards.check("Bash", {"command": "gh pr merge 13 -R acme/homebrew-tap --merge"}, config)
    assert "production" in guards.check("Bash", {"command": "gh pr merge 13 --merge"}, config, cwd=str(tap))
    assert guards.check("Bash", {"command": "gh pr merge 13 -R acme/other --merge"}, config) is None
    assert "production" in guards.check("Bash", {"command": "gh pr merge https://github.com/acme/homebrew-tap/pull/13 --merge"}, config)
    assert guards.check("Bash", {"command": "gh pr merge https://github.com/acme/other/pull/13 --merge"}, config, cwd=str(tap)) is None
    assert guards.check("Bash", {"command": f"git -C {tap} push origin main"}, {}) is None


@pytest.mark.parametrize("command", ["rm -rf ~", "rm -rf ~/workspaces", "rm -Rf /", "ls && rm -rf $HOME/workspaces"])
def test_recursive_delete_of_a_protected_root_is_refused(command):
    if "$HOME" in command:
        command = command.replace("$HOME", str(Path.home()))
    assert "protected" in guards.check("Bash", {"command": command}, {})


def test_recursive_delete_of_a_repository_root_is_refused_but_its_build_dir_is_not(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "build").mkdir()
    assert guards.check("Bash", {"command": f"rm -rf {repo}"}, {}) is not None
    assert guards.check("Bash", {"command": f"rm -rf {repo / 'build'}"}, {}) is None


def test_a_folder_that_holds_other_chats_work_copies_is_not_deleted_whole(tmp_path, monkeypatch):
    """The review of 5.84.0: `rm -rf .worktrees` ran unasked, with another chat's uncommitted work in it."""
    monkeypatch.setenv("HOME", str(tmp_path))
    copy = tmp_path / "acme" / ".worktrees" / "app-fix"
    copy.mkdir(parents=True)
    (copy / ".git").write_text("gitdir: /x/app/.git/worktrees/app-fix\n")
    (tmp_path / "acme" / "app" / ".build" / "checkouts" / "lib" / ".git").mkdir(parents=True)  # what a build fetched
    said = {line: guards.check("Bash", {"command": line}, {}, cwd=str(tmp_path / "acme")) or "" for line in (
        "rm -rf .worktrees", "rm -rf .worktrees/*", "find .worktrees -mindepth 1 -delete", "find .worktrees -maxdepth 1 -type d -exec rm -rf {} +",
        "rm -rf app/.build", "find .worktrees -name .DS_Store -delete")}
    assert ["refusing a recursive delete" in s for s in said.values()] == [True] * 4 + [False] * 2, said


@pytest.mark.parametrize("command,blocked", [("git push --force origin main", True),
                                             ("git push -f origin HEAD:master", True),
                                             ("git push --force origin feature/x", False),
                                             ("git status", False), ("ls -la", False)])
def test_force_push_only_to_default_branches_is_refused(command, blocked):
    assert (guards.check("Bash", {"command": command}, {}) is not None) is blocked


@pytest.mark.parametrize("tool,tool_input", [("exec_command", {"cmd": ["rm", "-rf", str(Path.home())]}),
                                             ("shell", {"command": ["bash", "-lc", "rm -rf ~"]}),
                                             ("local_shell", {"command": "rm -rf ~"}),
                                             ("bash", {"command": "rm -rf ~"})])  # Muse's spelling
def test_every_harness_shell_tool_is_guarded(tool, tool_input):
    assert guards.check(tool, tool_input, {}) is not None


def _hook(event, payload, env):
    return subprocess.run([sys.executable, "-m", "synthesis.hook", event], input=json.dumps(payload),
                          capture_output=True, text=True, env=env,
                          cwd=Path(__file__).resolve().parents[1])


def test_unreadable_config_blocks_sends_and_bash_but_not_other_tools(isolated_home, monkeypatch):
    import os
    isolated_home.mkdir(parents=True, exist_ok=True)
    (isolated_home / "config.json").write_text("{not json", encoding="utf-8")
    env = {**os.environ, "SYNTHESIS_HOME": str(isolated_home)}
    for tool in (SLACK, "Bash"):
        out = _hook("pre-tool-use", {"tool_name": tool, "tool_input": {"command": "ls"}}, env)
        assert json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    out = _hook("pre-tool-use", {"tool_name": "Read", "tool_input": {}}, env)
    assert out.stdout.strip() == ""


@pytest.mark.parametrize("found", ["[]", "null"])
def test_a_config_that_is_not_an_object_is_unreadable_as_one_that_is_not_json_is(isolated_home, found):
    """Review round 3, finding 22: JSON that is no object is no settings; every reader of the config refuses it as
    unreadable, and the hook says why instead of failing inside a guard."""
    import os
    from synthesis import paths
    isolated_home.mkdir(parents=True, exist_ok=True)
    (isolated_home / "config.json").write_text(found, encoding="utf-8")
    with pytest.raises(ValueError, match="is not a JSON object"):
        paths.config()
    env = {**os.environ, "SYNTHESIS_HOME": str(isolated_home)}
    out = json.loads(_hook("pre-tool-use", {"tool_name": "Bash", "tool_input": {"command": "ls"}}, env).stdout)["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny" and "synthesis guard config is unreadable" in out["permissionDecisionReason"]
    assert _hook("pre-tool-use", {"tool_name": "Read", "tool_input": {}}, env).stdout.strip() == ""


@pytest.mark.parametrize("found", ["{broken", "[]"])
@pytest.mark.parametrize("command", [["resume", "no-such-project"], ["sessions", "list"]])
def test_a_command_that_reads_an_unreadable_config_says_so_in_one_line(isolated_home, capsys, found, command):
    """The readers of `knowledge_roots`, `workspace_roots` and `sessions_repos` handle nothing themselves, so a config
    that was not JSON ended `synthesis resume` and `synthesis sessions list` in a traceback."""
    from synthesis import cli
    isolated_home.mkdir(parents=True, exist_ok=True)
    (isolated_home / "config.json").write_text(found, encoding="utf-8")
    assert cli.main(command) == 2
    said = capsys.readouterr()
    assert said.out == "" and said.err.strip().count("\n") == 0
    assert "the config cannot be read" in said.err and str(isolated_home / "config.json") in said.err


def test_unreadable_config_blocks_routed_calendar_and_mail_calls(isolated_home):
    import os
    isolated_home.mkdir(parents=True, exist_ok=True)
    (isolated_home / "config.json").write_text("{not json", encoding="utf-8")
    env = {**os.environ, "SYNTHESIS_HOME": str(isolated_home)}
    out = _hook("pre-tool-use", {"tool_name": "mcp__google__create_event", "tool_input": {"summary": "x"}}, env)
    assert json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_a_spent_or_expired_approval_leaves_no_file_behind(isolated_home, monkeypatch, principal):
    reason = guards.check(SLACK, MESSAGE, {})
    principal(reason)
    assert guards.check(SLACK, MESSAGE, {}) is None
    assert list((isolated_home / "approvals" / "grants").iterdir()) == []
    guards.check(SLACK, {**MESSAGE, "message": "another"}, {})
    import os
    import time
    old = time.time() - approvals.REPLY_SECONDS - approvals.START_SECONDS - 60
    for f in (isolated_home / "approvals" / "requests").iterdir():
        f.write_text(json.dumps({**json.loads(f.read_text()), "at": old}))
        os.utime(f, (old, old))
    code = approvals.request("send", "fresh", "fresh")
    assert [f.stem for f in (isolated_home / "approvals" / "requests").iterdir()] == [code]


# --- a protected root named another way (2026-11-11) -------------------------------------------------------
# Found while a review of the write guard was being answered: this guard read a delete's target and a push's
# branch as written, so a variable the same command assigned, a loop's list or another spelling of the folder on
# a file system that ignores case walked a recursive delete or a force push past it.

@pytest.mark.parametrize("command", [
    "D={root}; rm -rf \"$D\"",
    "R={root}/repo; rm -rf \"$R\"",
    "for d in {root} /tmp/elsewhere; do rm -rf \"$d\"; done",
    "rm -rf {upper}",
    "B=main; git push -f origin \"$B\"",
    "B=+main; git push origin $B",
])
def test_a_protected_root_named_through_a_variable_or_in_another_case_is_still_protected(tmp_path, command):
    root = tmp_path / "keep"
    (root / "repo" / ".git").mkdir(parents=True)
    command = command.format(root=root, upper=str(root).upper())
    assert guards.check("Bash", {"command": command}, {"protected_roots": [str(root)]}, cwd=str(tmp_path)) is not None


@pytest.mark.parametrize("command", ["T=$(mktemp -d); rm -rf \"$T\"", "D={scratch}; rm -rf \"$D\"",
                                     "for d in {scratch}/a {scratch}/b; do rm -rf \"$d\"; done", "B=feature/x; git push -f origin \"$B\""])
def test_a_variable_that_names_no_protected_root_changes_nothing(tmp_path, command):
    root = tmp_path / "keep"
    root.mkdir()
    command = command.format(scratch=tmp_path / "scratch")
    assert guards.check("Bash", {"command": command}, {"protected_roots": [str(root)]}, cwd=str(tmp_path)) is None


def test_a_shell_that_only_reads_a_script_publishes_nothing_and_a_sourced_script_is_read(tmp_path):
    """A seat's report, 2026-11-13 20:24-20:36: a local test that ran `sh -n` on two scripts was held as a deploy and,
    once approved, armed the rapid-redeploy brake for the real publish after it; `-n` reads a script and runs none of
    it. The other way round, `.` and `source` were not read at all, so a sourced script's deploy went through unasked.
    The first fix's review (5.20.1) showed options read after `-n` that make the shell run (`+n`, `+o noexec`, zsh's
    `-o exec`) and an `-n` that is another option's value (`--rcfile -n`): each runs, so each is held; an option this
    reader does not know reads the script. A sourced script is read whole, as a run one is, so a deploy anywhere in it
    is held, a function it only defines included: what a function's text runs cannot be told for sure."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    deploy = "npx wrangler pages deploy dist --project-name=site"
    (scripts / "publish.sh").write_text(f"#!/bin/sh\n{deploy}\n")
    (scripts / "env.sh").write_text('export OUT="${TMPDIR}/out"\nexport SITE=site\n')
    (scripts / "now.sh").write_text(f"{deploy}\n")
    (scripts / "lib.sh").write_text(f"publish() {{\n  {deploy}\n}}\n")
    for command in ("sh -n scripts/publish.sh", "bash -n scripts/publish.sh", "zsh -n scripts/publish.sh",
                    "bash -en scripts/publish.sh", "bash -o noexec scripts/publish.sh", "bash --norc -n scripts/publish.sh",
                    "source scripts/env.sh && echo ready",
                    ". scripts/env.sh && python3 build_plugin.py --out /tmp/x && diff -rq /tmp/x /tmp/y && sh -n scripts/publish.sh"):
        assert guards.check("Bash", {"command": command}, {}, cwd=str(tmp_path)) is None, command
    for command in ("bash -n +n scripts/publish.sh", "sh -n +n scripts/publish.sh", "bash -n +o noexec scripts/publish.sh",
                    "zsh -n -o exec scripts/publish.sh", "bash -o noexec +o noexec scripts/publish.sh",
                    "bash --rcfile -n scripts/publish.sh", "bash --init-file -n scripts/publish.sh",
                    "bash --frobnicate -n scripts/publish.sh", "source scripts/now.sh", ". scripts/now.sh",
                    ". -- scripts/now.sh", "builtin source scripts/now.sh", ". scripts/lib.sh && publish", ". scripts/lib.sh"):
        assert "production" in (guards.check("Bash", {"command": command}, {}, cwd=str(tmp_path)) or ""), command


def test_a_deploys_hold_says_the_approval_binds_to_its_command_and_head(tmp_path):
    """The same report's third point: an approval binds to the command and to the HEAD of each checkout it deploys, so
    the same command after a commit meets a new code; the hold says so. The first fix said it bound to the folder too,
    which the approval's digest never held (its review, F9), and in a checkout with no commit it named HEAD as HEAD."""
    site = tmp_path / "site"
    subprocess.run(["git", "init", "-q", str(site)], check=True)
    fresh = guards.check("Bash", {"command": "git push origin main"}, {"push_deploys": [str(site)]}, cwd=str(site))
    assert "HEAD HEAD" not in fresh and "run from" not in fresh, fresh
    (site / "index.html").write_text("hello\n")
    subprocess.run(["git", "-C", str(site), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(site), "commit", "-qm", "first"], check=True)
    head = subprocess.run(["git", "-C", str(site), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    said = guards.check("Bash", {"command": "git push origin main"}, {"push_deploys": [str(site)]}, cwd=str(site))
    assert f"site at HEAD {head[:10]}" in said and "run from" not in said, said


def test_an_alias_that_deploys_is_held_and_a_script_too_large_to_read_is_no_deploy(tmp_path):
    """5.20.1's review, F11: an alias whose value deploys, defined in a sourced script and used there, ran unasked. A
    script past the 256 KB this guard reads was held too until 2026-12-28, though nothing showed that it deploys."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "alias.sh").write_text("alias pub='npx wrangler pages deploy dist --project-name=site'\npub\n")
    (scripts / "huge.sh").write_text("#!/bin/sh\n" + "# filler\n" * 40000 + "echo done\n")
    for command in (". scripts/alias.sh", "alias pub='npx wrangler pages deploy dist'; pub"):
        assert "production" in (guards.check("Bash", {"command": command}, {}, cwd=str(tmp_path)) or ""), command
    for command in ("source scripts/huge.sh", "bash scripts/huge.sh", "alias ll='ls -la'; ll"):
        assert guards.check("Bash", {"command": command}, {}, cwd=str(tmp_path)) is None, command



RECORDED_SHAPE = """bash <<'EOF'
B="/tmp/a folder/sync"
N="$B/README.md"; O="$B/retired/2026-11-14/README.md.before"
echo "README: $(wc -l < "$O" | tr -d ' ')->$(wc -l < "$N" | tr -d ' ') lines, $(stat -f %z "$O")->$(stat -f %z "$N") bytes, sha $(shasum -a 256 < "$N" | cut -c1-12); diff +$(diff "$O" "$N" | grep -c '^>') -$(diff "$O" "$N" | grep -c '^<')"
for ws in a b c d e f g h i j; do
  r="$B/retired/2026-11-14/workspaces/$ws"
  echo "$ws: retired=$([ -f "$r/CLAUDE.md" ] && shasum -a 256 < "$r/CLAUDE.md" | cut -c1-12 || echo MISSING)$([ -e "$r/CLAUDE 2.md" ] && echo ' +CLAUDE-2!') live=$(cmp -s "$B/workspaces/$ws/CLAUDE.md" "$HOME/workspaces/$ws/CLAUDE.md" && echo ok || echo DIFF)"
done
date +%H:%M:%S
EOF"""


def test_a_heredoc_of_substitutions_in_a_loop_is_judged_within_the_hook_s_time(tmp_path):
    """2026-11-14: three commands of this shape took the guard 7 to 13 seconds, past the hook's 5, so Claude Code held
    them (onFailure: block) and, before 5.21.0, had let them through unjudged. The cost was a search over the whole
    script repeated for each of its characters."""
    import time
    start = time.perf_counter()
    guards.check("Bash", {"command": RECORDED_SHAPE}, {}, session={"session_id": "s", "cwd": str(tmp_path)})
    assert time.perf_counter() - start < 1.0


def test_the_guard_asks_where_a_path_leads_once_a_call(tmp_path, monkeypatch):
    """2026-11-15: the shape above took 1.11 s on CI's macOS runner under Apple's Python 3.9, past the line above,
    while this Mac took 0.31 s. Its time went to 11,746 questions of where a path leads (each a file-system lookup
    for every part of the path), the same paths asked again in each of the command's ten readings and for each of
    its words. The guard writes nothing while it judges, so each answer holds for the whole call; counted rather
    than timed, this holds on any runner."""
    import os
    real, asked = os.path.realpath, []
    monkeypatch.setattr(os.path, "realpath", lambda path, *a, **k: asked.append(path) or real(path, *a, **k))
    guards.check("Bash", {"command": RECORDED_SHAPE}, {}, session={"session_id": "s", "cwd": str(tmp_path)})
    assert len(asked) < 1000, f"{len(asked)} questions of where a path leads, {len(set(map(str, asked)))} paths"
