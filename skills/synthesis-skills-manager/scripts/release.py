"""Release synthesis-skills: preflight, one releaser at a time, publish, install in every harness,
then prove the installed bytes equal the tag.

    ~/.synthesis/v5/bin/synthesis-release --repo-root <checkout> [--dry-run]       # a release
    ~/.synthesis/v5/bin/synthesis-release --install-only --tag v<version>          # an install, after drift
    ... --dsh   # also synthesis's adapter into DeepSeek Harness, from the clone, on the principal's own code (C9)

The launcher install writes runs this file from the installed runtime with the interpreter pinned at install,
isolated; run so, alone on the line, it needs no code (the principal, 2026-11-15). A copy in a checkout goes back to
the chat that runs it. The checkout --repo-root names says what is released: it must be the canonical one, clean, at the
tip of GitHub's main. Everything built, pushed, exported and installed then comes from a fresh clone of what GitHub
serves, made by this run in the protected releases folder (review round 1 of 5.23.1, A1 to A3); this copy's own folder
gives only its imports, from the runtime it runs from.

Pushing is publishing (the marketplaces point at the repository), but each harness keeps its
own installed copy that does not follow the remote, so a pushed-but-uninstalled release
leaves every harness behind with nothing visibly wrong. The script therefore ends only when
each harness's installed files equal the tagged files, read at the folder the harness
reports loading, whatever its version label says.

Stages, each gating the next:
  1. Preflight: not a plugin cache; the canonical checkout (the synthesis-skills repository on GitHub as every remote,
     on main, its own git config running nothing); a clean tree; the three plugin manifests agree; the CHANGELOG's
     newest entry is this version; HEAD the tip of GitHub's main, read with git's own config left out, and the
     version's tag there (if any) HEAD; nothing older than the running runtime or GitHub's latest release; CI passed
     for HEAD on that repository. While its own run has not ended, the run of the pull request whose merge it is
     stands for it, only where GitHub and a fresh clone show that it tested exactly these files and passed every job
     (`pull_request_run`). An install names a tag GitHub serves, no older than either, and asks nothing of CI: the
     tests ran before the release was published.
  2. A fresh clone of the repository from GitHub at that commit, in the protected releases folder. An install's tag
     must be on its main and its stable there, where a release puts it.
  3. Release train: a board claim on the main checkout's CHANGELOG.md. Another live session
     holding it means another release is under way: refuse and name it.
  4. Publish from the clone: build the five collections from its commit and check them with its own build script
     (build_collections.py --tree, run from the clone in a process of its own), then
     create the tag, push main, stable, the tag and the collections, as the `collections` branch, in one atomic push;
     success is read back with `git ls-remote`, never from an exit status.
     Then the GitHub release for the tag, its notes the CHANGELOG entry, read back as latest,
     and a pull request on the Homebrew tap pointing the synthesis formula at the tag's
     archive, set to merge itself when the tap's install tests pass.
  5. Install with each harness's own commands (onboarding's setup.py; Muse from the clone), then verify each
     harness's bytes against the clone's tag. Claude Code is installed and verified in each other Claude folder the
     doctor checks too (every folder the config names, and ~/.claude from another seat), its commands run with
     CLAUDE_CONFIG_DIR naming that folder (A49).
  6. Install the stable runtime from the clone, its staged copy checked against the tag's listing before `current`
     moves and its launchers written by its own code; then, where Codex verified, declare the guard's hooks in Codex's
     own hooks.json from the verified folder, the only copy Codex runs (A47), which runs that runtime, with that
     runtime's own setup in a process of its own (`setup.py codex-hooks`, A56); then run its
     doctor through the launcher the install wrote, in a process of its own: the installed runtime's rules judge it,
     never this copy's, the release before (A55).
  7. Wait for the tap's pull request to merge and read the formula back from the tap's main.
Exit 0 only when every found harness and Claude folder verified, Codex's hooks are declared, the installed doctor is
healthy and Homebrew serves the tag; a hook approval only the person can give in a harness (Codex asks again only when
a release changes a declaration or an upgrade changes how it hashes one) is named as waiting, as the installed doctor
says, not counted. A doctor that gives no verdict leaves the release not complete.
A GitHub server error runs its stage again, up to three times: each stage reads what is published before acting.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]  # the runtime or plugin this copy runs from: its imports, never the repository
sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
for path in (PLUGIN, PLUGIN / "skills" / "synthesis-onboarding" / "scripts", Path(__file__).resolve().parent):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import setup  # noqa: E402  (each harness's install commands)
import folders  # noqa: E402  (OpenCode's and Antigravity's)
try:
    from synthesis import board, doctor, guards, install, paths  # noqa: E402
except ImportError as exc:  # no runtime beside this copy; one that fails otherwise as it loads keeps its traceback
    print(f"{__file__} needs the synthesis runtime, which cannot be imported ({exc}), so nothing ran. Run it from the "
          "installed synthesis-skills plugin or a checkout of it", file=sys.stderr)
    sys.exit(2)

MANIFESTS = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".muse-plugin/plugin.json", ".dsh-plugin/package.json",
             ".antigravity-plugin/plugin.json", ".opencode-plugin/package.json", "synthesis/adapters/opencode/guard/package.json")
LOADABLE = ("skills/", "synthesis/", "hooks/", ".claude-plugin/", ".codex-plugin/", ".muse-plugin/", ".antigravity-plugin/", ".opencode-plugin/")
IGNORED = ("__pycache__", ".DS_Store")
GITHUB = guards.GITHUB_REMOTE
# The repository a release publishes, which preflight requires (5.24.0), and the tap whose formula follows its tags.
CANONICAL, TAP = guards.RELEASE_REPOSITORY, "synthesisengineering/homebrew-tap"
# What git reads and runs for a release is the repository's own objects and nothing its config adds: replace refs
# ignored, hooks and a file monitor off (5.24.0). Run as a script, every git it starts ignores replace refs too.
GIT = ("git", "--no-replace-objects", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false")
CANONICAL_URL = f"https://github.com/{CANONICAL}.git"
BUILD = "skills/synthesis-skills-manager/scripts/build_collections.py"  # the collections' build, the clone's own copy
TAG = re.compile(r"v\d+\.\d+\.\d+")
STALE_CLONE = 6 * 3600  # seconds: no release runs this long, so an older clone whose run is gone is left over
BASES = 20  # the most commits main may hold that a pull request's head does not, for its run to stand for its merge's
# The events that say a pull request's base was changed, or moved back while it was open: a run before one tested a
# merge into something main no longer is.
BASE_MOVES = ("query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name){pullRequest("
              "number:$number){timelineItems(first:1,itemTypes:[BASE_REF_CHANGED_EVENT,"
              "AUTOMATIC_BASE_CHANGE_SUCCEEDED_EVENT,BASE_REF_FORCE_PUSHED_EVENT]){nodes{__typename}}}}}")
FORMULA = "Formula/synthesis.rb"
FAILED = {"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"}
# GitHub's own server errors, which the same request usually gets past a moment later. An error body GitHub sends
# empty reaches gh as "unexpected end of JSON input".
TRANSIENT = re.compile(r"HTTP 5\d\d|Bad Gateway|Service Unavailable|Gateway Time-?out|unexpected end of JSON input|"
                       r"connection reset|i/o timeout|TLS handshake timeout", re.I)


def clean_env() -> dict:
    """git's environment for what it reads from GitHub: no global or system config, so nothing rewrites where it
    connects; a push keeps the person's config, for their credentials, and is read back this way."""
    return {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0"}


def git(repo: Path, *args: str, timeout: float = 600, clean: bool = False) -> subprocess.CompletedProcess:
    return setup.run([*GIT, "-C", str(repo), *args], timeout, env=clean_env() if clean else None)


def manifest_version(repo: Path) -> tuple:
    found = {}
    for name in MANIFESTS:
        try:
            found[name] = json.loads((repo / name).read_text(encoding="utf-8")).get("version")
        except (OSError, ValueError) as exc:
            return None, f"{name}: {exc}"
    versions = set(found.values())
    if len(versions) != 1 or not re.fullmatch(r"\d+\.\d+\.\d+", str(next(iter(versions)))):
        return None, "manifest versions disagree or are missing: " + ", ".join(f"{k}={v}" for k, v in found.items())
    return versions.pop(), "the manifests agree"


def changelog_version(repo: Path) -> str:
    match = re.search(r"^## \[?(\d+\.\d+\.\d+)\]?", (repo / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    return match.group(1) if match else ""


def changelog_entry(repo: Path, version: str) -> str:
    text = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(rf"^## \[?{re.escape(version)}\]?[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return match.group(1).strip() if match else ""


def retrying(stage, *args, attempts: int = 3, wait: float = 20, sleep=time.sleep, **kwargs):
    """Run a stage again after a GitHub server error. Every stage reads what is already published before it acts,
    so a second run finishes the first one's work: on 2026-11-05 GitHub answered 502 to a release it had created
    and to a tap pull request it had not opened, and one release took three runs by hand."""
    for attempt in range(1, attempts + 1):
        try:
            return stage(*args, **kwargs)
        except setup.SetupError as exc:
            if attempt == attempts or not TRANSIENT.search(str(exc)):
                raise
            print(f"GitHub server error, trying again in {wait * attempt:g} s: {exc}", flush=True)
            sleep(wait * attempt)


def _gh(run, sleep, repo: Path, *argv: str) -> tuple:
    """(what a `gh` read printed, parsed, or None; its last line), read again after a GitHub server error."""
    for attempt in range(1, 4):
        proc = run(["gh", *argv], 60, cwd=str(repo))
        if proc.returncode == 0 or attempt == 3 or not TRANSIENT.search(setup._tail(proc)):
            break
        sleep(10 * attempt)
    return (setup._json(proc.stdout) if proc.returncode == 0 else None), setup._tail(proc)


def ci_state(repo: Path, sha: str, run=setup.run, sleep=time.sleep) -> tuple:
    """(passed, detail) for HEAD's CI on GitHub. Unknown is not passed. While HEAD's own run has not ended, or where it
    failed only for want of a machine, the run of the pull request whose merge HEAD is stands for it, where GitHub and a
    fresh clone show that it tested HEAD's files."""
    runs, tail = _gh(run, sleep, repo, "run", "list", "-R", f"github.com/{CANONICAL}", "--commit", sha, "--json",
                     "databaseId,status,conclusion,workflowName", "--limit", "50")
    if not isinstance(runs, list):
        return False, f"cannot read CI for {sha[:12]} (is gh installed and signed in?): {tail}"
    if not runs:
        return False, f"no CI run for {sha[:12]} yet; push it and wait for CI"
    pending = [r.get("workflowName", "?") for r in runs if r.get("status") != "completed"]
    ended = [r for r in runs if r.get("status") == "completed" and r.get("conclusion") not in ("success", "skipped", "neutral")]
    failed = [r.get("workflowName", "?") for r in ended]
    if not pending and not failed:
        return True, f"CI passed for {sha[:12]} ({len(runs)} run(s))"
    detail = f"CI for {sha[:12]}: running {pending or 'none'}, failed {failed or 'none'}"
    unserved = [unserved_jobs(repo, r, run, sleep) for r in ended]
    if not all(unserved):  # a run of these files that failed is newer evidence than a pull request's run that passed
        return False, detail
    why = f"GitHub gave its own run no machine for {sum(unserved)} job(s)" if unserved else "its own run has not ended"
    stands, how = pull_request_run(repo, sha, {*pending, *failed}, run, sleep)
    if not stands:
        return False, (f"{detail}; the pull request's run does not stand for it: {how}"
                       + (f"; {why}: run its failed jobs again" if unserved else ""))
    print(f"{how}; {why}", flush=True)  # the release's own output names the run it went by
    return True, f"{how}; {why}"


def listed_jobs(repo: Path, one: dict, run, sleep) -> list:
    """Every job of the latest attempt of a workflow run, as GitHub's API lists them; [] when it does not show them all."""
    jobs = _gh(run, sleep, repo, "api", f"repos/{CANONICAL}/actions/runs/{one.get('databaseId')}/jobs?filter=latest&per_page=100")[0]
    listed = jobs.get("jobs") if isinstance(jobs, dict) else None
    whole = isinstance(listed, list) and jobs.get("total_count") == len(listed) and all(isinstance(j, dict) for j in listed)
    return listed if whole else []


def unserved_jobs(repo: Path, one: dict, run, sleep) -> int:
    """How many jobs of a failed run GitHub gave no machine, when that is all that failed it, and 0 otherwise. Such a run
    says nothing against the files: on 2026-12-23 every test group of 5.76.1's main passed, GitHub had no Mac for its
    sandbox jobs twice in a row, and an approved release and install were refused as if a test had failed."""
    jobs = listed_jobs(repo, one, run, sleep) if one.get("conclusion") == "failure" else []
    return sum(job.get("conclusion") == "cancelled" for job in jobs) if no_runner({"jobs": jobs}) else 0


def pull_request_run(repo: Path, sha: str, workflows: set, run=setup.run, sleep=time.sleep) -> tuple:
    """(stands, detail): whether the pull request whose merge `sha` is had a run of each of `workflows` that tested
    exactly these files and passed every job. GitHub must name the pull request, into main from a branch of this
    repository, its base never changed and never moved back; `other_files` must find no other files that a run on its
    head can have tested; every pull request from that branch must have been into main, since a run on the same commit
    for another base tested another merge; and every run for the head must have passed, the pull request's own in
    every job, none skipped. What GitHub or git does not show is not assumed: the release then waits for HEAD's own
    run, as before."""
    def read(*argv: str):
        return _gh(run, sleep, repo, *argv)[0]
    pulls = read("api", f"repos/{CANONICAL}/commits/{sha}/pulls")
    merges = [p for p in pulls if isinstance(p, dict) and p.get("merge_commit_sha") == sha] if isinstance(pulls, list) else []
    pull = merges[0] if len(merges) == 1 else {}
    source, number, (owner, name) = pull.get("head") or {}, pull.get("number"), CANONICAL.split("/")
    head, branch = source.get("sha"), source.get("ref")
    if (not head or not branch or not isinstance(number, int) or (pull.get("base") or {}).get("ref") != "main"
            or (source.get("repo") or {}).get("full_name") != CANONICAL):
        return False, f"GitHub names no pull request into main, from a branch of {CANONICAL}, whose merge {sha[:12]} is"
    moved = read("api", "graphql", "-f", f"query={BASE_MOVES}", "-f", f"owner={owner}", "-f", f"name={name}", "-F",
                 f"number={number}")
    try:
        moves = moved["data"]["repository"]["pullRequest"]["timelineItems"]["nodes"]
    except (KeyError, TypeError):
        moves = None
    if moves != []:
        return False, f"pull request #{number}'s base is not shown to have been main throughout, never moved back"
    other = other_files(sha, head)
    if other:
        return False, other
    same = read("api", "--method", "GET", f"repos/{CANONICAL}/pulls", "-f", "state=all", "-f", f"head={owner}:{branch}",
                "-f", "per_page=100")
    if (not isinstance(same, list) or not 0 < len(same) < 100
            or any(not isinstance(p, dict) or (p.get("base") or {}).get("ref") != "main" for p in same)):
        return False, (f"not every pull request from the branch {branch} is shown to be into main, so a run on "
                       f"{head[:12]} may have tested another merge")
    runs = read("run", "list", "-R", f"github.com/{CANONICAL}", "--commit", head, "--json",
                "databaseId,event,headBranch,status,conclusion,workflowName", "--limit", "50")
    if (not isinstance(runs, list) or len(runs) >= 50 or any(
            not isinstance(r, dict) or r.get("status") != "completed" or r.get("conclusion") != "success" for r in runs)):
        return False, f"not every run for {head[:12]}, the pull request's head, is shown complete and passed"
    own = [r for r in runs if r.get("event") == "pull_request" and r.get("headBranch") == branch]
    if not workflows or not workflows <= {r.get("workflowName") for r in own}:
        return False, f"pull request #{number} has no run of {sorted(workflows)} on {head[:12]}"
    for one in own:
        listed = listed_jobs(repo, one, run, sleep)
        if not listed or any(j.get("conclusion") != "success" for j in listed):
            return False, f"run {one.get('databaseId')} of pull request #{number} is not shown to have passed every job"
    return True, f"CI passed for the files of {sha[:12]} in pull request #{number}'s run on {head[:12]} ({len(own)} run(s), every job)"


def other_files(sha: str, head: str) -> str:
    """Why a pull request's run on `head` may have tested other files than the merge `sha` holds; nothing when it
    cannot have. Read in a fresh clone, GitHub's own objects, as a release builds from one, never in the checkout. Such
    a run tests `head` merged into main as main stood when the run began. So `sha` must be the merge of `head` that
    left its files as they were, and merging `head` into each commit main may have stood at since `head` last held it
    (every commit main has that `head` has not; a bounded number) must give those files again."""
    try:
        clone = fresh_clone(sha)
    except setup.SetupError as exc:
        return str(exc)
    try:
        def out(*args: str):
            done = git(clone, *args, clean=True)
            return done.stdout.split() if done.returncode == 0 else None
        parents = (out("rev-list", "--parents", "-n", "1", sha) or [])[1:]
        tree = out("rev-parse", "--verify", "--quiet", f"{sha}^{{tree}}")
        if (len(parents) != 2 or parents[1] != head or not tree
                or out("rev-parse", "--verify", "--quiet", f"{head}^{{tree}}") != tree):
            return f"{sha[:12]} is not a merge of {head[:12]} that left its files as they were"
        since = out("rev-list", f"--max-count={BASES + 1}", parents[0], f"^{head}")
        if since is None or len(since) > BASES:
            return f"main holds more than {BASES} commits that {head[:12]} does not, or git cannot list them"
        for base in since:
            if out("merge-tree", "--write-tree", base, head) != tree:
                return f"its run may have begun when main stood at {base[:12]}, where merging {head[:12]} gives other files"
        return ""
    finally:
        remove_clone(clone)


def github_state(version: str, run=setup.run) -> dict:
    """What GitHub serves for the canonical repository, read with git's own config left out: the tip of main and the
    commit the version's tag names ('' for none); {} when it cannot be read."""
    tag = f"refs/tags/v{version}"
    listed = run([*GIT, "ls-remote", "--symref", CANONICAL_URL, "HEAD", "refs/heads/main", tag, f"{tag}^{{}}"], 120,
                 env=clean_env())
    if listed.returncode:
        return {}
    found = dict(reversed(line.split("\t", 1)) for line in listed.stdout.splitlines() if "\t" in line and not line.startswith("ref:"))
    return {"main": found.get("refs/heads/main", ""), "tag": found.get(f"{tag}^{{}}", found.get(tag, ""))}


def floor_problems(version: str, run=setup.run, running=None) -> list:
    """Nothing older than the running runtime or GitHub's latest release, its highest version tag, is released or
    installed (review round 1 of 5.23.1, A1: `--install-only` installed any earlier release as the runtime). The tags
    are read with git and its own config left out, never with a `gh` found on PATH (round 2, N7). Unread is refused."""
    want = install.version_tuple(version)
    running = install.version(paths.home() / "current") if running is None else running
    read = run([*GIT, "ls-remote", "--tags", CANONICAL_URL, "refs/tags/v*"], 120, env=clean_env())  # git, never a gh on
    tags = re.findall(r"\trefs/tags/v(\d+\.\d+\.\d+)$", read.stdout, re.M) if read.returncode == 0 else []  # PATH (N7)
    latest = max(map(install.version_tuple, tags), default=())
    return [f"v{version} is older than the running runtime ({'.'.join(map(str, running))}); nothing older installs"] * bool(
        running and want < running) + ([f"cannot read GitHub's latest release of {CANONICAL}: {setup._tail(read)}"] if not latest
                                       else [f"v{version} is older than GitHub's latest release (v{'.'.join(map(str, latest))})"] * (want < latest))


def preflight(repo: Path, ci=None, github=None, floor=None) -> tuple:
    """(version, commit, problems) for a release of the checkout `repo`: the commit is the one it read, and the one the
    release then clones (review round 2, N10: read again later, a moved main was released). Nothing is pushed or
    installed unless problems is empty. A checkout that is not the canonical one is refused before git runs anything
    its config could start."""
    ci, github, floor = ci or ci_state, github or github_state, floor or floor_problems
    problems = []
    if "cache" in repo.parts and "plugins" in repo.parts or "muse-bundle" in repo.parts:
        return None, "", [f"{repo} is an installed plugin copy, not a source checkout"]
    if Path(git(repo, "rev-parse", "--show-toplevel").stdout.strip() or "/").resolve() != repo.resolve():
        return None, "", [f"{repo} is not the root of a git checkout"]
    named = guards.release_checkout(str(repo))
    if named:
        return None, "", [f"{repo} is not the canonical checkout: {'; '.join(named)}"]
    if git(repo, "status", "--porcelain").stdout.strip():
        problems.append("the tree has uncommitted changes")
    version, detail = manifest_version(repo)
    if version is None:
        return None, "", problems + [detail]
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    tag = git(repo, "rev-parse", "--verify", "--quiet", f"refs/tags/v{version}^{{commit}}").stdout.strip()
    if changelog_version(repo) != version:
        problems.append(f"CHANGELOG's newest entry is {changelog_version(repo) or 'missing'}, manifests say {version}")
    if tag and tag != head:
        problems.append(f"v{version} already tags another commit; bump the version")
    served = github(version)
    if not served:
        problems.append(f"cannot read {CANONICAL} on GitHub")
    elif served["main"] != head:
        problems.append(f"HEAD {head[:12]} is not the tip of {CANONICAL} main ({served['main'][:12] or 'unread'}): release "
                        "only what is merged there; pull, or merge its pull request first")
    if served and served["tag"] and served["tag"] != head:
        problems.append(f"{CANONICAL} already has v{version} at {served['tag'][:12]}; bump the version")
    problems += floor(version)
    passed, detail = ci(repo, head)
    return version, head, problems + ([] if passed else [detail])


def install_preflight(tag: str, github=None, floor=None) -> tuple:
    """(version, commit, problems) for installing `tag`: GitHub serves it, and it is no older than the running runtime or
    GitHub's latest release. That it is released is read in the fresh clone (`released`). It asks nothing of CI, so it
    needs no `gh` and no GitHub account: the release passed its tests before it was published. Until 5.81.1 it read them
    again, and a second run of files that had passed, cut off at its time limit on a busy Mac, refused the release."""
    version = tag[1:]
    sha = (github or github_state)(version).get("tag", "")
    return version, sha, ([] if sha else [f"{CANONICAL} serves no {tag}"]) + (floor or floor_problems)(version)


def fresh_clone(sha: str) -> Path:
    """A clone of the canonical repository that this run makes from GitHub, with git's own config left out, in the
    protected releases folder, checked out at `sha`. git computes each object's id as it fetches it, and no agent writes
    there, so what the release builds, pushes, exports and installs is what GitHub serves (review round 1 of 5.23.1, A2
    and A3: the checkout's own objects, rewritten after preflight's check, were built and installed). Clones an
    earlier run left are removed first."""
    folder = paths.home() / "releases"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(".clone-*"):  # only those of runs that ended long ago: another run's is its own (round 2, N8),
        if not _running(old.name[len(".clone-"):].split("-")[0]) and time.time() - old.stat().st_mtime > STALE_CLONE:
            shutil.rmtree(old, ignore_errors=True)  # one this run cannot see (another sandbox's) included
    where = folder / f".clone-{os.getpid()}-{os.urandom(6).hex()}"  # a name no earlier run left (round 3, M4)
    made = setup.run([*GIT, "clone", "--quiet", "--no-local", "--no-checkout", CANONICAL_URL, str(where)], 900, env=clean_env())
    moved = git(where, "checkout", "--quiet", "--detach", sha, clean=True) if made.returncode == 0 else made
    if made.returncode or moved.returncode or git(where, "rev-parse", "HEAD", clean=True).stdout.strip() != sha:
        remove_clone(where)
        raise setup.SetupError(f"cannot make a fresh clone of {CANONICAL} at {sha[:12]}: {setup._tail(moved)}")
    return where


def _running(pid: str) -> bool:
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (ValueError, OSError):
        return True  # one this run cannot signal, or a name it cannot read, may be another run's: it stays
    return True


def remove_clone(where: Path) -> None:
    """Removes a clone this run made, and nothing else: a folder named `.clone-*` in the releases folder."""
    if where and Path(where).parent == paths.home() / "releases" and Path(where).name.startswith(".clone-"):
        shutil.rmtree(where, ignore_errors=True)


def released(clone: Path, sha: str) -> bool:
    """Whether GitHub's main and stable both hold `sha`. A release moves stable once its tests have passed, and a first
    install reads that branch too; a tag alone is one that anybody who may push can make."""
    return all(git(clone, "merge-base", "--is-ancestor", sha, f"refs/remotes/origin/{branch}", clean=True).returncode == 0
               for branch in ("main", "stable"))


def runtime_listing(clone: Path, ref: str) -> dict:
    """{path: blob id} at `ref` for every file the runtime takes from a plugin (`install.takes`), of the skills that commit's
    own install.py says the runtime carries, read from the same tree, never the running runtime's list (A16): none for a
    commit with no runtime package, install.Refused for one whose install.py says no readable list."""
    tree = {}
    for line in filter(None, git(clone, "ls-tree", "-r", "-z", ref, clean=True).stdout.split("\0")):
        meta, path = line.split("\t", 1)
        tree[path] = meta.split()[2]
    declared = git(clone, "cat-file", "blob", tree["synthesis/install.py"], clean=True) if "synthesis/install.py" in tree else None
    names = () if declared is None else install.carried_in(declared.stdout if declared.returncode == 0 else "",
                                                             f"{ref}:synthesis/install.py")
    return {path: blob for path, blob in tree.items() if install.takes(path, names)}


def train_path(repo: Path) -> str:
    """CHANGELOG.md of the main checkout, so releases from different worktrees still collide."""
    common = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())
    return str((common.parent if common.name == ".git" else repo) / "CHANGELOG.md")


def hold_train(repo: Path, session: str, version: str) -> str:
    try:
        board.claim(session, [train_path(repo)], goal=f"release v{version}", harness=paths.harness())
    except board.ClaimConflict as exc:
        raise setup.SetupError(f"another release is under way: {exc}. Wait for it, or message that session "
                               "with `synthesis msg`; a stale holder is the principal's to release")
    return train_path(repo)


def collections(repo: Path, dry_run: bool = False) -> tuple:
    """(the git tree of the collections built from HEAD's commit, the branch that publishes them), built and checked
    before anything is tagged or pushed, so collections that fail a check publish nothing. The build is the clone's own
    script, run from the clone with this interpreter, isolated, in a process of its own: this copy is the installed
    runtime's, an earlier release, whose build is not the one this release ships (review round 1 of C8, B3: C8's own
    release stopped at the earlier build's check). It writes the tree into the clone's objects; a dry run writes none."""
    script = Path(repo) / BUILD
    if not script.is_file():
        raise setup.SetupError(f"cannot build the collections: {repo} holds no {BUILD}")
    proc = setup.run([sys.executable, "-I", "-B", str(script), "--repo-root", str(repo), "--tree",
                      *(["--dry-run"] if dry_run else [])], 900, env=clean_env())
    lines = (proc.stdout or "").strip().splitlines()
    first = lines[0] if lines else ""
    made = re.match(r"(?:tree ([0-9a-f]{40,64})|checked) branch (\S+):", first)
    if proc.returncode == 0 and made and bool(made.group(1)) != dry_run:
        return made.group(1) or "", made.group(2)
    if proc.returncode == 1 and first.startswith("refused: "):
        raise setup.SetupError(f"the collections fail {len(lines) - 1} check{'s' * (len(lines) > 2)}, so nothing was "
                               f"published: {'; '.join(lines[1:4])}")
    said = first[len("cannot continue: "):] if first.startswith("cannot continue: ") else setup._tail(proc)
    raise setup.SetupError(f"cannot build the collections: {said}")


def collections_head(repo: Path, remote: str, branch: str, tree: str, version: str, made: dict) -> str:
    """The commit the collections branch moves to on this remote: its head there when that already holds these folders
    (a run again after a server error), else a commit on top of that head with these folders as its tree, so a release
    never rewrites the branch a harness installs from. The commit takes the release commit's identity and time and names
    it, unsigned, so every remote that shares a head gets the one commit, made once (`made`, by head), on this run or
    any other (R1-22 of 5.22.0's review: each remote got its own)."""
    listed = git(repo, "ls-remote", remote, f"refs/heads/{branch}", timeout=120, clean=True)
    if listed.returncode:
        raise setup.SetupError(f"{remote}: cannot read its {branch} branch: {setup._tail(listed)}")
    head = listed.stdout.split()[0] if listed.stdout.strip() else ""
    fetched = git(repo, "fetch", "--no-tags", "--quiet", remote, f"refs/heads/{branch}", clean=True) if head else None
    if fetched and fetched.returncode:
        raise setup.SetupError(f"{remote}: cannot fetch its {branch} branch: {setup._tail(fetched)}")
    if head and git(repo, "rev-parse", f"{head}^{{tree}}").stdout.strip() == tree or head in made:
        return made.get(head, head)
    stamp = git(repo, "log", "-1", "--format=%H%x00%cn%x00%ce%x00%cI", "HEAD").stdout.strip().split("\0")
    who = {f"GIT_{role}_{part}": value for role in ("AUTHOR", "COMMITTER")
           for part, value in zip(("NAME", "EMAIL", "DATE"), stamp[1:])}
    done = setup.run([*GIT, "-C", str(repo), "commit-tree", "--no-gpg-sign", tree, *(["-p", head] if head else []),
                      "-m", f"Collections of v{version}", "-m", f"Built from {stamp[0]}, the commit v{version} tags."],
                     600, env={**os.environ, **who})
    if done.returncode:
        raise setup.SetupError(f"cannot commit the collections: {setup._tail(done)}")
    made[head] = done.stdout.strip()
    return made[head]


def check_approved_start(repo: Path, tree: str, start_by: str) -> None:
    """Check the person's two explicit conditions against the fresh clone and UTC clock."""
    try:
        deadline = datetime.strptime(start_by, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise setup.SetupError("start-by must be a UTC timestamp in YYYY-MM-DDTHH:MM:SSZ form") from None
    if time.time() > deadline.timestamp():
        raise setup.SetupError(f"the approved last start was {start_by}; a fresh release decision is required")
    observed = git(repo, "rev-parse", "--verify", "HEAD^{tree}")
    if observed.returncode or observed.stdout.strip() != tree:
        raise setup.SetupError(f"the release tree differs from the approved tree {tree}; a fresh release decision is required")


def publish(repo: Path, version: str, dry_run: bool = False, condition: tuple = ()) -> list:
    head, tag = git(repo, "rev-parse", "HEAD").stdout.strip(), f"v{version}"
    refspecs = ["HEAD:refs/heads/main", "HEAD:refs/heads/stable", f"refs/tags/{tag}:refs/tags/{tag}"]
    remotes = sorted({line.split()[0] for line in git(repo, "remote", "-v").stdout.splitlines()
                      if line.endswith("(push)")})
    if not remotes:
        raise setup.SetupError("no push remote is configured")
    tree, branch = collections(repo, dry_run)
    if dry_run:
        return [f"would tag {tag} at {head[:12]} and push {' '.join(refspecs)} to {', '.join(remotes)}, with the "
                f"collections built from it as {branch}"]
    if not git(repo, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}").stdout.strip():
        made = git(repo, "tag", "-a", tag, "-m", f"Release {tag}")
        if made.returncode:
            raise setup.SetupError(f"cannot create {tag}: {setup._tail(made)}")
    lines, commits = [], {}  # the collections commit for each head the remotes hold: one for those that share one
    for remote in remotes:  # one atomic push per remote: main, stable, the tag and the collections move together or not
        moved = collections_head(repo, remote, branch, tree, version, commits)
        if condition and not lines:  # building collections and reading remote state may have taken past the deadline
            check_approved_start(repo, *condition)
        pushed = git(repo, "push", "--atomic", remote, *refspecs, f"{moved}:refs/heads/{branch}")
        seen = dict(reversed(line.split("\t")) for line in git(
            repo, "ls-remote", remote, "refs/heads/main", "refs/heads/stable", f"refs/heads/{branch}",
            f"refs/tags/{tag}*", timeout=120, clean=True).stdout.splitlines() if "\t" in line)
        seen[f"refs/tags/{tag}"] = seen.get(f"refs/tags/{tag}^{{}}", seen.get(f"refs/tags/{tag}"))  # peeled
        wrong = [r for r in ("refs/heads/main", "refs/heads/stable", f"refs/tags/{tag}") if seen.get(r) != head]
        said = [f"{', '.join(wrong)} do not point at {head[:12]}"] * bool(wrong) + [
            f"refs/heads/{branch} does not point at {moved[:12]}"] * (seen.get(f"refs/heads/{branch}") != moved)
        if said:
            raise setup.SetupError(f"{remote}: {', and '.join(said)} after the push ({setup._tail(pushed)})")
        lines.append(f"{remote}: main, stable and {tag} at {head[:12]}, {branch} at {moved[:12]}")
    return lines


def github_release(repo: Path, version: str, dry_run: bool = False, run=setup.run) -> list:
    """The GitHub release for the tag, marked latest: a visitor reads GitHub's release list as the current version,
    and on 2026-11-02 it still showed a 4.x release as latest because v5 releases created none."""
    tag = f"v{version}"
    slugs = sorted({m.group(1) for m in map(GITHUB.match, git(repo, "remote", "-v").stdout.split()) if m})
    if not slugs:
        return ["no GitHub remote, so no GitHub release"]
    if dry_run:
        return [f"would create the GitHub release {tag} on {', '.join(slugs)}, latest, notes from the CHANGELOG"]
    lines = []
    for slug in slugs:
        if run(["gh", "release", "view", tag, "-R", slug, "--json", "tagName"]).returncode:
            made = run(["gh", "release", "create", tag, "-R", slug, "--verify-tag", "--latest", "--title",
                        f"Synthesis {version}", "--notes", changelog_entry(repo, version) or f"Release {tag}"])
            if made.returncode:
                raise setup.SetupError(f"{slug}: cannot create the GitHub release {tag}: {setup._tail(made)}")
        listed = run(["gh", "release", "list", "-R", slug, "--json", "tagName,isLatest", "--limit", "20"])
        latest = [r.get("tagName") for r in setup._json(listed.stdout) or [] if r.get("isLatest")]
        if latest != [tag]:
            raise setup.SetupError(f"{slug}: GitHub shows {', '.join(latest) or 'no release'} as latest, not {tag}")
        lines.append(f"{slug}: GitHub release {tag}, latest")
    return lines


def archive(version: str) -> str:
    return f"https://github.com/{CANONICAL}/archive/refs/tags/v{version}.tar.gz"


def archive_sha256(url: str) -> str:
    """The archive's checksum as Homebrew computes it, downloaded with curl as Homebrew does: python.org's
    Python on macOS cannot verify GitHub's certificate until its own certificate step has run."""
    try:
        got = subprocess.run(["curl", "-fsSL", "--retry", "3", "--max-time", "300", url], capture_output=True,
                             timeout=330, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise setup.SetupError(f"cannot download {url}: {exc}") from exc
    if got.returncode or not got.stdout:
        raise setup.SetupError(f"cannot download {url}: "
                               + (got.stderr.decode(errors="replace").strip() or f"curl exit {got.returncode}"))
    return hashlib.sha256(got.stdout).hexdigest()


def tap_formula(run, ref: str = "main") -> dict:
    """The formula file on the tap: its text and blob id."""
    read = run(["gh", "api", f"repos/{TAP}/contents/{FORMULA}?ref={ref}"])
    found = setup._json(read.stdout) or {}
    if read.returncode or "content" not in found:
        raise setup.SetupError(f"cannot read {TAP} {FORMULA}: {setup._tail(read)}")
    return {"text": base64.b64decode(found["content"]).decode("utf-8"), "sha": found["sha"]}


def serves(text: str, version: str, digest: str = "") -> bool:
    return f'url "{archive(version)}"' in text and (not digest or f'sha256 "{digest}"' in text)


def homebrew_formula(repo: Path, version: str, dry_run: bool = False, run=setup.run, fetch=archive_sha256) -> tuple:
    """Open the tap pull request that points the synthesis formula at this tag, to merge itself when the tap's
    install tests pass: ([lines], {"pr", "sha256"} or None). From 5.0.3 to 5.3.11 every release left the formula
    behind, so `brew install` users ran 5.0.3's onboarding and missed every fix to it."""
    slugs = {m.group(1) for m in map(GITHUB.match, git(repo, "remote", "-v").stdout.split()) if m}
    if CANONICAL not in slugs:
        return ["not the canonical repository, so the Homebrew formula is left alone"], None
    if dry_run:
        return [f"would point {TAP} {FORMULA} at v{version} by a pull request that merges when its install tests "
                "pass, then read it back from the tap's main"], None
    current, digest, branch = tap_formula(run), fetch(archive(version)), f"synthesis-{version}"
    if serves(current["text"], version, digest):
        return [f"{TAP}: Homebrew already serves synthesis {version}"], None
    listed = setup._json(run(["gh", "pr", "list", "-R", TAP, "--head", branch, "--state", "open",
                              "--json", "url"]).stdout) or []
    pr = listed[0]["url"] if listed else ""
    if not pr:  # the branch starts at the tap's main, whatever an earlier attempt left on it
        main = (setup._json(run(["gh", "api", f"repos/{TAP}/git/ref/heads/main"]).stdout) or {}).get("object", {})
        made = run(["gh", "api", "-X", "POST", f"repos/{TAP}/git/refs", "-f", f"ref=refs/heads/{branch}",
                    "-f", f"sha={main.get('sha', '')}"])
        if made.returncode:
            made = run(["gh", "api", "-X", "PATCH", f"repos/{TAP}/git/refs/heads/{branch}", "-f",
                        f"sha={main.get('sha', '')}", "-F", "force=true"])
        text = re.sub(r'(?m)^(\s*url ")[^"]*"', rf'\g<1>{archive(version)}"', current["text"], count=1)
        text = re.sub(r'(?m)^(\s*sha256 ")[0-9a-f]{64}"', rf'\g<1>{digest}"', text, count=1)
        steps = [made, run(["gh", "api", "-X", "PUT", f"repos/{TAP}/contents/{FORMULA}", "-f",
                            f"message=synthesis {version}", "-f", f"branch={branch}", "-f", f"sha={current['sha']}",
                            "-f", "content=" + base64.b64encode(text.encode("utf-8")).decode("ascii")])]
        failed = [setup._tail(step) for step in steps if step.returncode]
        if failed or not serves(text, version, digest):
            raise setup.SetupError(f"cannot prepare {TAP} {branch}: "
                                   + (failed[0] if failed else "the formula has no url and sha256 lines to set"))
        opened = run(["gh", "pr", "create", "-R", TAP, "--head", branch, "--base", "main", "--title",
                      f"synthesis {version}", "--body", f"Points the synthesis formula at [v{version}]"
                      f"(https://github.com/{CANONICAL}/releases/tag/v{version}). Opened by synthesis-skills' "
                      "release.py; it merges when the formula acceptance checks pass."])
        pr = opened.stdout.strip().splitlines()[-1] if opened.returncode == 0 and opened.stdout.strip() else ""
        if not pr:
            raise setup.SetupError(f"cannot open the {TAP} pull request: {setup._tail(opened)}")
    armed = run(["gh", "pr", "merge", pr, "-R", TAP, "--auto", "--merge"])
    if armed.returncode:
        raise setup.SetupError(f"cannot set {pr} to merge when its checks pass: {setup._tail(armed)}")
    return [f"{TAP}: {pr} points the formula at v{version} and merges when its install tests pass"], \
        {"pr": pr, "version": version, "sha256": digest, "branch": branch}


def no_runner(run: dict) -> bool:
    """Every job of a workflow run that did not pass was cancelled before a step ran, with no machine named where GitHub
    names one: GitHub gave it no runner, and the summary `ci` job failed only for that (tap #17's macOS job, 2026-11-05)."""
    missed = [job for job in run.get("jobs") or [] if job.get("name") != "ci" and job.get("conclusion") != "success"]
    return bool(missed) and all(job.get("conclusion") == "cancelled" and not job.get("steps") and not job.get("runner_name")
                                for job in missed)


def homebrew_merged(formula: dict, run=setup.run, sleep=time.sleep, interval: float = 20,
                    timeout: float = 1800) -> list:
    """Wait for the tap pull request to merge, then read the formula Homebrew serves from the tap's main.
    A failed check whose job never got a runner is run again, up to three times."""
    reruns = 0
    for _ in range(max(1, int(timeout / interval))):
        view = setup._json(run(["gh", "pr", "view", formula["pr"], "-R", TAP, "--json",
                                "state,statusCheckRollup"]).stdout) or {}
        failing = [check for check in view.get("statusCheckRollup") or []
                   if str(check.get("conclusion") or check.get("state") or "").upper() in FAILED]
        failed = sorted(check.get("name") or check.get("context") or "?" for check in failing)
        if view.get("state") == "MERGED":
            break
        links = [re.search(r"/runs/(\d+)", check.get("detailsUrl") or "") for check in failing]
        ids = sorted({link.group(1) for link in links if link}) if view.get("state") != "CLOSED" else []
        runs = [setup._json(run(["gh", "run", "view", i, "-R", TAP, "--json", "status,jobs"]).stdout) or {}
                for i in ids]
        if any(r.get("status") not in (None, "completed") for r in runs):
            failed = []  # running again: the pull request still shows the checks from before the rerun
        elif runs and reruns < 3 and all(map(no_runner, runs)) and all(
                run(["gh", "run", "rerun", i, "-R", TAP, "--failed"]).returncode == 0 for i in ids):
            reruns, failed = reruns + 1, []
            print(f"{formula['pr']}: GitHub gave a job no runner; rerun {reruns} of 3", flush=True)
        if view.get("state") == "CLOSED" or failed:
            raise setup.SetupError(f"{formula['pr']} did not merge ({', '.join(failed) or 'closed'}); Homebrew "
                                   "still serves the previous release")
        sleep(interval)
    else:
        raise setup.SetupError(f"{formula['pr']} had not merged after {int(timeout / 60)} minutes")
    if not serves(tap_formula(run)["text"], formula["version"], formula["sha256"]):
        raise setup.SetupError(f"{formula['pr']} merged, but {TAP} main does not serve v{formula['version']}")
    # The tap deletes a merged branch itself; if it has not, the release deletes its own. One left fails nothing.
    gone = run(["gh", "api", "-X", "DELETE", f"repos/{TAP}/git/refs/heads/{formula['branch']}"])
    tail = setup._tail(gone) if gone.returncode else ""
    left = f"; branch {formula['branch']} left: {tail}" if tail and "Reference does not exist" not in tail else ""
    return [f"{TAP}: Homebrew serves synthesis {formula['version']} ({formula['pr']} merged{left})"]


def blob_id(path: Path) -> str:
    data = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def tree_differences(repo: Path, ref: str, root: Path) -> list:
    """Every tracked file at `ref` must be in `root` with the same bytes; an extra loadable file
    (one a harness would read as a skill, hook or runtime) is a difference too."""
    listing = git(repo, "ls-tree", "-r", "-z", ref).stdout.split("\0")
    tracked, problems = {}, []
    for line in filter(None, listing):
        meta, path = line.split("\t", 1)
        tracked[path] = meta.split()[2]
    for path, sha in sorted(tracked.items()):
        installed = root / path
        if not os.path.lexists(installed):
            problems.append(f"missing {path}")
        elif blob_id(installed) != sha:
            problems.append(f"differs {path}")
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_file() and rel.startswith(LOADABLE) and rel not in tracked and not any(i in rel for i in IGNORED):
            problems.append(f"extra {rel}")
    return problems


def installed_root(client: str, binary: str):
    entry = setup.plugin_entry(client, binary)
    if not entry:
        return None, ""
    path = entry.get("cache_path") if client == "muse" else entry.get("path")
    return (Path(path) if path else None), str(entry.get("version", ""))


def clone_problems(clone: Path, sha: str, version: str) -> list:
    """Why the release's clone may no longer be the commit the release verified (combined review round 1 of 22.8 with
    22.18, C8: each harness command a release runs is found where this user writes, and may be the agent's): its HEAD
    elsewhere, its tag moved, or a tracked file changed."""
    head = git(clone, "rev-parse", "--verify", "HEAD^{commit}", clean=True)
    tag = git(clone, "rev-parse", "--verify", "--quiet", f"refs/tags/v{version}^{{commit}}", clean=True)
    status = git(clone, "status", "--porcelain", "--untracked-files=no", clean=True)
    return ([f"its HEAD is not {sha[:12]}"] * (head.returncode != 0 or head.stdout.strip() != sha)
            + [f"its v{version} names another commit"] * (tag.returncode == 0 and tag.stdout.strip() != sha)
            + ["a tracked file in it changed"] * (status.returncode != 0 or bool(status.stdout.strip())))


def held_to(clone: Path, sha: str, version: str, after: str) -> None:
    """Stop the release where a command it ran changed its clone: nothing from that clone is installed."""
    problems = clone_problems(clone, sha, version)
    if problems:
        raise setup.SetupError(f"{after} changed the release's clone ({'; '.join(problems)}), so nothing from it is installed")


def install_and_verify(repo: Path, version: str, clients: list, dry_run: bool = False, check=None) -> tuple:
    """(lines, verified roots, harnesses found). A harness not on this Mac is skipped, not failed. `check(client)` runs
    after each harness's own commands (`held_to`). Claude Code is also installed and verified in each other Claude folder
    it serves here, each found as a harness of its own (`install_seats`, A49)."""
    lines, verified, found = [], {}, []
    for client in clients:
        binary = doctor.find_client(client)
        if binary:
            found.append(client)
            lines += install_harness(client, client, binary, repo, version, dry_run, check, verified)
        else:
            lines.append(f"{client}: not on this Mac; skipped")
        if client == "claude":
            seat_lines, seats = install_seats(binary, repo, version, dry_run, check, verified)
            lines, found = lines + seat_lines, found + seats
    return lines, verified, found


def install_harness(label: str, client: str, binary: str, repo: Path, version: str, dry_run: bool, check, verified: dict,
                    then: str = "") -> list:
    """The lines of installing the plugin with `client`'s own commands, then verifying the folder it reports loading
    against the tag, `label` naming it; a verified folder goes into `verified` under `label`, and `then` is the step that
    finishes one that is not."""
    lines = []
    try:
        said = setup.install_plugin(client, binary, source=repo, at=f"v{version}", dry_run=dry_run)
        lines.append(label + said[len(client):] if label != client and said.startswith(f"{client}:") else said)
        if dry_run:
            return lines
        root, reported = installed_root(client, binary)
        problems = [f"reports {reported or 'nothing'}, not {version}"] if reported != version else []
        problems += tree_differences(repo, f"v{version}", root) if root else ["reports no installed folder"]
    except setup.SetupError as exc:
        problems = [str(exc)]
    if check:
        check(label)
    if problems:
        lines.append(f"{label}: NOT verified: " + "; ".join(problems[:6]) + (f"; {then}" if then else ""))
    else:
        verified[label] = root
        lines.append(f"{label}: verified, the installed files at {root} equal v{version}")
    return lines


def claude_seats() -> list:
    """Each Claude Code folder synthesis serves here beside the one this process's own Claude Code uses (CLAUDE_CONFIG_DIR,
    else ~/.claude): every folder the config names (`claude_homes`, and each `browser_routing` workspace's `claude_home`),
    and ~/.claude where this process names another, the folders the doctor checks (`paths.claude_dirs`, strictly read).
    OSError or ValueError, saying why, for a config that cannot be read or that names a folder wrongly."""
    own = paths.resolved(paths.transcript_roots()["claude-code"].parent)
    return [folder for folder in paths.claude_dirs(paths.config(), strict=True) if paths.resolved(folder) != own]


def _config_dir(value) -> None:
    if value is None:
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
    else:
        os.environ["CLAUDE_CONFIG_DIR"] = value


@contextlib.contextmanager
def seat(folder: Path):
    """Within it, Claude Code's own commands, and setup's reads of Claude Code's folder, are those of `folder`'s own
    sessions: CLAUDE_CONFIG_DIR naming it, or unset for ~/.claude (`doctor._seat_env`); the variable is put back after."""
    before = os.environ.get("CLAUDE_CONFIG_DIR")
    _config_dir(doctor._seat_env(folder).get("CLAUDE_CONFIG_DIR"))
    try:
        yield
    finally:
        _config_dir(before)


def signed_in(binary: str) -> tuple:
    """(True or False, as `claude auth status --json` says Claude Code is signed in for the folder this process names, or
    None where it says neither; the last line it printed)."""
    proc = setup.run([binary, "auth", "status", "--json"], 60)
    said = setup._json(proc.stdout)
    return (said["loggedIn"] if isinstance(said, dict) and isinstance(said.get("loggedIn"), bool) else None), setup._tail(proc)


def install_seats(binary, repo: Path, version: str, dry_run: bool, check, verified: dict) -> tuple:
    """(lines, labels found) for installing the plugin into each other Claude folder Claude Code serves here
    (`claude_seats`), labelled as the doctor labels it, with Claude Code's own commands run as that folder's sessions run
    them (`seat`), its installed files then verified against the tag (`install_harness`). A folder whose Claude Code is
    not signed in, or does not say, is installed all the same, as the config and the doctor say to install before a seat
    signs in, with a note (review round 1 of A49, finding 1). A folder that is not there (it is never made) or whose
    install or verification fails is named with the step that finishes it and never verified, so the release is not
    complete; so is each of them where Claude Code is not on this Mac, and a config whose Claude folders cannot be read
    (A49: a release left each such folder behind, and the doctor failed it)."""
    then = (f"then install this release with `{doctor._short(paths.home() / 'bin' / 'synthesis-release')} --install-only --tag "
            f"v{version} --clients claude`")
    try:
        folders = claude_seats()
    except (OSError, ValueError) as exc:
        return [f"claude homes: NOT installed: the config's Claude folders cannot be read ({exc}), so no Claude folder but "
                f"this process's own was installed: correct the config, {then}"], ["claude homes"]
    lines, found = [], []
    for folder in folders:
        label = f"claude {doctor._short(folder)}"
        found.append(label)
        if not binary or not folder.is_dir():
            lines.append(f"{label}: {'would not install' if dry_run else 'NOT installed'}: " + (
                f"claude is not on this Mac: install Claude Code, {then}" if not binary else "the folder is not there: install "
                "the plugin into it (setup.py plugin, with CLAUDE_CONFIG_DIR naming it) before its seat signs in"))
            continue
        with seat(folder):
            state, said = signed_in(binary)
            lines += install_harness(label, "claude", binary, repo, version, dry_run, check, verified, f"fix that, {then}")
        if state is not True:  # installed all the same: the plugin is in place for the seat's first session
            lines.append(f"{label}: note: " + ("its Claude Code is not signed in; the plugin is in place for its first session "
                         "once it signs in" if state is False else f"`claude auth status --json` did not say whether its Claude "
                         f"Code is signed in ({said}); the plugin is installed all the same"))
    return lines, found


DOCTOR_SECONDS = 600  # the doctor bounds each question it asks (45 s for a harness's listing): ten minutes is a stuck
# one; the installed setup's Codex declaration (A56) is held to the same bound
STATUSES = ("fail", "unknown", "warn", "info", "ok")  # every status the doctor reports, in the order doctor.report sorts them


def doctor_checks(text: str) -> list:
    """[(check, whether it waits on the person)] from the report `synthesis doctor --json` printed, or ValueError saying
    why it cannot be read: no JSON object, no checks, or a check whose fields are not text, whose status this copy does
    not know (it could not tell a failure) or whose `waits_on_person` is neither true nor false. Only a failing check
    waits; one that names no `waits_on_person`, as a doctor before A55 prints none, waits by this copy's own rule."""
    report = doctor.json_in(text)
    rows, found = report.get("checks") if isinstance(report, dict) else None, []
    if not isinstance(report, dict) or not (isinstance(rows, list) and rows):
        raise ValueError("no report" if not isinstance(report, dict) else "a report with no checks")
    for row in rows:
        if not (isinstance(row, dict) and all(isinstance(row.get(key), str) for key in ("status", "name", "detail"))
                and row["status"] in STATUSES and isinstance(row.get("waits_on_person", False), bool)):
            raise ValueError(f"a check it cannot read ({json.dumps(row)[:120]})")
        check = doctor.Check(row["status"], row["name"], row["detail"])
        found.append((check, check.status == "fail" and row.get("waits_on_person", doctor.waits_on_person(check))))
    return found


def _run_installed_doctor(argv: list, timeout: float) -> subprocess.CompletedProcess:
    """On timeout, signal the installed doctor and give its process group the usual cleanup grace."""
    from tempfile import TemporaryFile
    from synthesis.wait import _stop

    try:
        with TemporaryFile() as out, TemporaryFile() as err:
            proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True)
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                _stop(proc)
                return subprocess.CompletedProcess(argv, 124, "", str(exc))
            except BaseException:
                _stop(proc)
                raise
            out.seek(0)
            err.seek(0)
            return subprocess.CompletedProcess(argv, code, out.read().decode("utf-8", "replace"),
                                               err.read().decode("utf-8", "replace"))
    except OSError as exc:
        return subprocess.CompletedProcess(argv, 127, "", str(exc))


def installed_doctor(home: Path, run=_run_installed_doctor, seconds: float = DOCTOR_SECONDS) -> tuple:
    """(healthy, lines) of the release's closing check: the doctor of the runtime the release installed, run through the
    launcher its install wrote (`<home>/bin/synthesis doctor --json`) in a process of its own, never this copy's doctor,
    the release before, whose rules are older (A55: a release carrying a fix to the doctor, as A54's to the Codex trust
    hash, was judged by the doctor without it). Its checks are printed with this copy's `doctor.report`, then each that
    waits on the person; healthy is no failing check but those. Fails closed: a doctor that cannot start, does not finish,
    prints no report this copy can read, or exits otherwise than its report says (1 with a failing check, 0 with none:
    A55's review round 1) gives no verdict, and the release is not complete, on one line."""
    command, verdict = f"{doctor._short(Path(home) / 'bin' / 'synthesis')} doctor --json", "with no verdict the release is not complete"
    began = time.perf_counter()
    done = run([str(Path(home) / "bin" / "synthesis"), "doctor", "--json"], seconds)
    if done.returncode in (124, 127):  # setup.run's own: the limit reached, or no start
        how = f"did not finish within {seconds:g} s" if done.returncode == 124 else f"could not start ({setup._tail(done)})"
        return False, [f"doctor: {command} {how}; {verdict}"]
    try:
        found = doctor_checks(done.stdout or "")
    except ValueError as exc:
        return False, [f"doctor: {command} exited {done.returncode}, and the release finds {exc} in what it printed "
                       f"({setup._tail(done)[:200]}); {verdict}"]
    failing = sum(check.status == "fail" for check, _ in found)
    if done.returncode != (1 if failing else 0):  # the doctor exits 1 where a check fails, 0 where none does
        return False, [f"doctor: {command} exited {done.returncode} with a report of {failing} failing check"
                       f"{'s' * (failing != 1)}, where the doctor exits {1 if failing else 0}; {verdict}"]
    lines = doctor.report([check for check, _ in found], (time.perf_counter() - began) * 1000).splitlines()
    lines += [f"waiting on your approval ({check.name}): {check.detail}" for check, waits in found if waits]  # the person's to give
    return not any(check.status == "fail" and not waits for check, waits in found), lines


def installed_codex_hooks(home: Path, plugin_root, run=setup.run, seconds: float = DOCTOR_SECONDS) -> tuple:
    """(declared, lines): the guard's hooks declared in Codex's own hooks.json by the setup of the runtime the release
    installed, `setup.py codex-hooks --plugin-root <the folder verified>`, in a process of its own (A56). This copy's setup
    is the release before's: 5.36.0's install declared with it, copied the new plugin commands' folder argument into
    ~/.codex/hooks.json, and Codex dropped its approval of three hooks. A setup that cannot start, does not finish, exits
    otherwise than 0 or prints nothing declares nothing the release counts, and each is named as it failed."""
    script = Path(home) / "current" / "skills" / "synthesis-onboarding" / "scripts" / "setup.py"
    done = run([sys.executable, "-I", "-S", str(script), "codex-hooks", "--plugin-root", str(plugin_root)], seconds)
    said = [line for line in (done.stdout or "").splitlines() if line.strip()]
    if done.returncode == 0 and said:
        return True, said
    why = (f"the installed runtime's setup did not finish within {seconds:g} s" if done.returncode == 124 else
           f"the installed runtime's setup could not start ({setup._tail(done)})" if done.returncode == 127 else
           "the installed runtime's setup printed nothing, so what it declared cannot be read" if done.returncode == 0 else
           f"the installed runtime's setup exited {done.returncode} ({setup._tail(done)})" if not said else
           said[-1][len("codex hooks: "):] if said[-1].startswith("codex hooks: ") else said[-1])
    return False, said[:-1] + [f"codex hooks: NOT declared: {why}"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="release.py", description=__doc__.split("\n\n")[0], allow_abbrev=False)
    parser.add_argument("--repo-root", type=Path, help="a release: the canonical checkout, never this copy's folder")
    parser.add_argument("--tag", default="", help="an install: the tag to install, as GitHub serves it")
    parser.add_argument("--approved-tree", help="the exact Git tree in a conditional release decision")
    parser.add_argument("--start-by", help="its agreed last start in UTC, YYYY-MM-DDTHH:MM:SSZ")
    parser.add_argument("--clients", type=setup.client_selection, default=list(doctor.HARNESSES),
                        help=f"comma-separated clients from {', '.join(doctor.HARNESSES)}. Add --dsh for DeepSeek Harness")
    parser.add_argument("--install-only", action="store_true", help="install and verify --tag from a fresh clone")
    parser.add_argument("--dry-run", action="store_true", help="check and print the plan; change nothing")
    parser.add_argument("--session", default="", help="this session's id (default: the harness's own)")
    parser.add_argument("--dsh", action="store_true", help="also install synthesis's adapter into DeepSeek Harness from the "
                        "clone, as setup.py dsh does, which waits for the principal's own code (C9)")
    args = parser.parse_args(argv)
    if args.install_only != bool(args.tag) or args.install_only == bool(args.repo_root):
        parser.error("a release names --repo-root; --install-only names --tag and no --repo-root")
    if args.tag and not TAG.fullmatch(args.tag):
        parser.error("--tag takes a tag such as v5.23.1")
    condition = (args.approved_tree, args.start_by) if args.approved_tree is not None or args.start_by is not None else ()
    if condition and (args.install_only or not re.fullmatch(r"[0-9a-f]{40}", args.approved_tree or "") or
                      not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", args.start_by or "")):
        parser.error("a conditional release needs both --approved-tree (40 hex digits) and --start-by (UTC), with --repo-root")
    repo = args.repo_root.resolve() if args.repo_root else None
    own = PLUGIN.parent.parent  # the synthesis home whose runtime this copy is, when it runs from one
    if PLUGIN.parent.name == "releases" and os.path.realpath(paths.home()) != os.path.realpath(own):
        print(f"refused before publishing anything:\n  this run's synthesis home {paths.home()} is not {own}, where the "
              "runtime it runs from is installed; run it through that home's launcher (round 2, N2)")
        return 1
    if args.install_only:
        version, sha, problems = install_preflight(args.tag)
    else:
        version, sha, problems = preflight(repo)  # the commit it read, never read again (round 2, N10)
    if problems:
        print("refused before publishing anything:\n  " + "\n  ".join(problems))
        return 1
    lines, train, formula, clone, unfinished = [f"preflight: v{version} ready"], "", None, None, False
    try:
        clone = fresh_clone(sha)
        if condition:
            check_approved_start(clone, *condition)
            lines.append(f"approved tree {args.approved_tree}, latest start {args.start_by}, CI passed for main at {sha}")
        if args.install_only and not released(clone, sha):
            raise setup.SetupError(f"{args.tag} is not on {CANONICAL} main and stable; install only what is released there")
        if manifest_version(clone)[0] != version:
            raise setup.SetupError(f"GitHub's {sha[:12]} does not hold v{version}")
        listing = runtime_listing(clone, sha)  # read before any harness command runs, from the commit verified (C8)
        if not args.install_only:
            session = args.session or paths.session_id()
            if not session:
                raise setup.SetupError("no session id to hold the release train; run inside a harness or pass --session")
            holders = board.holders(train_path(repo), exclude=session)
            if args.dry_run and holders:
                raise setup.SetupError(f"another release is under way: {holders[0].session} ({holders[0].goal})")
            train = "" if args.dry_run else hold_train(repo, session, version)
            lines += retrying(publish, clone, version, args.dry_run, **({"condition": condition} if condition else {}))
            lines += retrying(github_release, clone, version, args.dry_run)
            held_to(clone, sha, version, "gh")
            opened, formula = retrying(homebrew_formula, clone, version, args.dry_run)
            held_to(clone, sha, version, "gh")
            lines += opened
        installed, verified, found = install_and_verify(clone, version, args.clients, args.dry_run,
                                                        lambda client: held_to(clone, sha, version, f"{client}'s own command"))
        lines += installed
        if not args.dry_run:  # the stable runtime from the clone, its staged copy checked against the verified commit's listing
            held_to(clone, sha, version, "a command the release ran")
            lines.append(install.install(clone, expected=listing))
            if "codex" in verified:  # Codex runs the guard from its own hooks.json alone, which runs that runtime (A47),
                declared, said = installed_codex_hooks(paths.home(), verified["codex"])  # declared by its setup (A56);
                lines, unfinished = lines + said, unfinished or not declared  # the doctor judges approvals by each Codex's own version
            if "opencode" in verified:
                folders.reload(doctor.find_client("opencode"))  # its guard is a file of that runtime
        if args.dsh:  # DeepSeek Harness only when asked: the adapter from the clone, on the principal's own code (C9)
            try:
                lines += setup.install_dsh(clone, args.dry_run, {"session_id": args.session or paths.session_id()})
            except setup.SetupError as exc:
                lines, unfinished = lines + [f"dsh: NOT installed: {exc}"], True
    except install.Unapproved as exc:  # the runtime waits for the principal's code: a rollback, or no grant from the hook
        print("\n".join(lines + [f"runtime: {exc}"] + ([f"the release train ({train}) stays claimed by this session"] if train else [])),
              flush=True)
        return 2
    except (setup.SetupError, install.Refused) as exc:
        print("\n".join(lines + [f"stopped: {exc}"] + ([f"the release train ({train}) stays claimed by this "
                                                         "session; fix the cause and rerun"] if train else [])))
        return 1
    finally:
        remove_clone(clone)
    if train:
        board.release(args.session or paths.session_id(), [train])
    healthy = True
    print("\n".join(lines), flush=True)
    if not args.dry_run:  # the installed runtime's own doctor, in a process of its own (A55)
        healthy, said = installed_doctor(paths.home())
        print("\n".join(said), flush=True)
    complete = args.dry_run or (healthy and found and set(verified) == set(found) and not unfinished)
    if formula:  # the tap's install tests ran while the harnesses installed
        try:
            print("\n".join(retrying(homebrew_merged, formula)), flush=True)
        except setup.SetupError as exc:
            print(f"Homebrew: {exc}", flush=True)
            complete = False
    print(("release complete: " if complete else "release NOT complete: ") + f"v{version}")
    return 0 if complete else 1


if __name__ == "__main__":
    sys.exit(main())
