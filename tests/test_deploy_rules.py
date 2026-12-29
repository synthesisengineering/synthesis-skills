"""R3.2 and R3.7: which commands deploy which site, and the date rules no approval overrides."""

import json
import subprocess
import time
from pathlib import Path

import pytest

from synthesis import approvals, guards

FIX = json.loads((Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "incidents.json").read_text(encoding="utf-8"))
HOUR, DAY = 3600, 86400
# The live post's one moment: when the fixture and a test each read the clock, a slow runner can put them in
# different minutes and the test expects a date the post never had (2026-10-27, CI on macOS).
LIVE = time.time() - 7 * DAY


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def _stamp(when, fmt="%Y-%m-%dT%H:%M:%S"):
    return time.strftime(fmt, time.localtime(when))


def _post(site, slug, when, layout="flat_article_layout", date=None):
    shape = FIX[layout]
    t = time.localtime(when)
    rel = shape["path"].format(slug=slug, yyyy=f"{t.tm_year:04d}", mm=f"{t.tm_mon:02d}", dd=f"{t.tm_mday:02d}")
    path = site / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(shape["text"].replace("{date}", date or _stamp(when)), encoding="utf-8")
    return rel


def _commit(site, message="update"):
    _git(site, "add", "-A")
    _git(site, "commit", "-qm", message)


@pytest.fixture
def site(tmp_path):
    """A site repository published to origin/main, with one live post from last week."""
    root = tmp_path / "site"
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    _post(root, "last-week", LIVE)
    _commit(root, "first post")
    subprocess.run(["git", "init", "-q", "--bare", str(tmp_path / "origin.git")], check=True)
    _git(root, "remote", "add", "origin", str(tmp_path / "origin.git"))
    _git(root, "push", "-q", "origin", "main")
    (tmp_path / "elsewhere").mkdir()
    return root


def _push(site, config=None, cwd=None):
    config = config or {"push_deploys": [str(site)]}
    return guards.check("Bash", {"command": f"git -C {site} push origin main"}, config, cwd=str(cwd or site.parent / "elsewhere"))


@pytest.fixture(autouse=True)
def _principal(principal):
    global _approve
    _approve = principal


# --- which command deploys which site ----------------------------------------------------------

def test_every_incident_shape_of_a_site_push_is_a_deploy(site):
    shapes = FIX["git_c_push"]
    elsewhere = site.parent / "elsewhere"
    for command in shapes["commands"]:
        command = command.replace("{site}", str(site))
        reason = guards.check("Bash", {"command": command}, {"push_deploys": [str(site)]}, cwd=str(elsewhere))
        assert reason and "production" in reason, command
    for command in shapes["not_pushes"]:
        command = command.replace("{site}", str(site))
        assert guards.check("Bash", {"command": command}, {"push_deploys": [str(site)]}, cwd=str(elsewhere)) is None, command


def test_a_push_is_attributed_to_the_directory_the_command_names(site, tmp_path):
    other = tmp_path / "other"
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    config = {"push_deploys": [str(site)]}
    assert guards.check("Bash", {"command": f"cd {site} && git push"}, config, cwd=str(other)) is not None
    assert guards.check("Bash", {"command": f"cd {site} && cd {other} && git push"}, config, cwd=str(other)) is None
    assert guards.check("Bash", {"command": "git push"}, config, cwd=str(other)) is None
    assert guards.check("Bash", {"command": "git push"}, config, cwd=str(site / "astro-site")) is not None
    assert guards.check("Bash", {"command": f"(cd {site} && npm run build); git push"}, config, cwd=str(other)) is None


def test_a_push_from_a_linked_worktree_of_a_site_is_a_deploy(site, tmp_path):
    _git(site, "worktree", "add", "-q", str(tmp_path / "site-wt"), "-b", "fix")
    assert _push(tmp_path / "site-wt", config={"push_deploys": [str(site)]}) is not None


def test_a_push_to_a_branch_a_site_is_served_from_is_a_deploy_whatever_its_default_branch_is(site):
    _git(site, "checkout", "-q", "-b", "develop")
    _git(site, "push", "-q", "origin", "develop")
    _git(site, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/develop")
    for goal, deploys in (("main", True), ("develop:production", True), ("HEAD:gh-pages", True), ("develop:feature/x", False), ("--dry-run main", False)):
        said = guards.check("Bash", {"command": f"git push origin {goal}"}, {"push_deploys": [str(site)]}, cwd=str(site))
        assert ("production" in (said or "")) is deploys, (goal, said)


@pytest.mark.parametrize("name, more, asks", [
    ("deploy-production", {}, True), ("terraform-apply", {}, True), ("run-db-migrations", {}, True), ("plan-apply-prod", {}, True),
    ("deploy-status-page", {}, True), ("deploy-dev-portal", {}, True), ("promote-to-live", {}, True),
    ("nightly", {"variables": [{"key": "DEPLOY_TO_PROD", "value": "true"}]}, True), ("nightly", {"variables": [{"key": "STAGE", "value": "production"}]}, True),
    ("nightly", {}, False), ("deploy-staging", {}, False), ("inspect-prod", {}, False), ("check-release", {}, False), ("rollback-preview", {}, False),
    ("deploy-non-prod", {}, False), ("nightly", {"variables": [{"key": "DEPLOY_TO_PROD", "value": "false"}]}, False)])
def test_a_pipeline_that_changes_what_people_use_asks_and_a_check_or_a_test_run_does_not(tmp_path, name, more, asks):
    given = {"target": {"type": "pipeline_ref_target", "ref_type": "branch", "ref_name": "main", "selector": {"type": "custom", "pattern": name}}, **more}
    said = guards.check("Bash", {"command": f"bkt api /repositories/acme/shop/pipelines/ --method POST -d '{json.dumps(given)}'"}, {}, cwd=str(tmp_path))
    assert ("changes what people use" in (said or "")) is asks, said


@pytest.mark.parametrize("command", [
    "cat > notes.md <<'EOF'\nrm -rf ~\ngit push origin main\nEOF\nls",       # a file being written, not run
    "git commit -m \"$(cat <<'EOF'\nfix site push\nEOF\n)\"",
    "diff <(git -C {site} show HEAD:a.md) <(cat a.md)",                    # read-only shapes the old guard refused
    "for f in *.md; do grep -c push \"$f\"; done",
    "cd {site} && git log --oneline | head -3 2>&1",
])
def test_text_that_only_mentions_a_push_or_a_delete_is_neither(site, command):
    command = command.replace("{site}", str(site))
    assert guards.check("Bash", {"command": command}, {"push_deploys": [str(site)]}, cwd=str(site)) is None


@pytest.mark.parametrize("command", ["bash <<'EOF'\nrm -rf ~\nEOF", "cat <<EOF | sh\ncd {site} && git push\nEOF",
                                     "cd {elsewhere} && echo hi\nrm -rf ~"])
def test_a_heredoc_fed_to_a_shell_and_a_later_line_are_still_checked(site, command):
    command = command.replace("{site}", str(site)).replace("{elsewhere}", str(site.parent / "elsewhere"))
    assert guards.check("Bash", {"command": command}, {"push_deploys": [str(site)]}, cwd=str(site.parent)) is not None


def test_a_build_deploy_inside_a_wrapper_shell_targets_the_site_it_names(site):
    _post(site, "tomorrow", time.time() + DAY)  # untracked, so only a build deploy sees it
    command = f"bash -lc 'cd {site} && npx wrangler pages deploy dist --project-name=site'"
    assert "before its stated date" in guards.check("Bash", {"command": command}, {}, cwd=str(site.parent / "elsewhere"))


# --- a page never goes live before its date ----------------------------------------------------

@pytest.mark.parametrize("layout", ["flat_article_layout", "nested_article_layout"])
def test_a_future_dated_post_is_refused_in_both_layouts(site, layout):
    rel = _post(site, "tomorrow", time.time() + DAY, layout)
    _commit(site)
    reason = _push(site)
    assert "never go live before its stated date" in reason and rel in reason
    assert not (approvals.paths.approvals() / "requests").exists()  # no approval is even asked for


def test_an_approved_deploy_is_still_refused_and_its_approval_is_not_spent(site):
    command = f"cd {site} && npx wrangler pages deploy dist"
    elsewhere = str(site.parent / "elsewhere")
    _approve(guards.check("Bash", {"command": command}, {}, cwd=elsewhere))
    early = site / _post(site, "early", time.time() + 2 * HOUR)  # untracked: HEAD, and so the approval, unchanged
    assert "before its stated date" in guards.check("Bash", {"command": command}, {}, cwd=elsewhere)
    early.unlink()
    assert guards.check("Bash", {"command": command}, {}, cwd=elsewhere) is None


def test_a_few_minutes_ahead_is_clock_skew_not_a_future_post(site):
    _post(site, "now", time.time() + 5 * 60)
    _commit(site)
    assert "production" in _push(site)


def test_a_date_with_a_zone_is_read_in_that_zone(site):
    ahead = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 2 * HOUR))
    _post(site, "zoned", 0, date=ahead)
    _commit(site)
    assert "before its stated date" in _push(site)


def test_a_date_only_post_for_tomorrow_is_refused(site):
    _post(site, "tomorrow", 0, date=_stamp(time.time() + 2 * DAY, "%Y-%m-%d"))
    _commit(site)
    assert "before its stated date" in _push(site)


# --- a published date never changes ------------------------------------------------------------

def test_redating_a_live_post_is_refused_naming_both_dates(site):
    live = LIVE
    _post(site, "last-week", live - DAY)
    _commit(site, "redate")
    reason = _push(site)
    assert "Published dates never change" in reason
    assert _stamp(live, "%Y-%m-%d %H:%M") in reason and _stamp(live - DAY, "%Y-%m-%d %H:%M") in reason


def test_editing_a_live_post_without_moving_its_date_is_an_ordinary_deploy(site):
    page = site / FIX["flat_article_layout"]["path"].format(slug="last-week")
    text = page.read_text(encoding="utf-8")
    date_line = next(line for line in text.splitlines() if line.startswith("date:"))
    same_moment = date_line.replace("T", " ")  # the same moment written another way
    page.write_text(text.replace(date_line, same_moment).replace("Body text.", "Corrected body text."), encoding="utf-8")
    _post(site, "new-today", time.time() - HOUR)
    _commit(site, "edit and add")
    assert "production" in _push(site)


def test_without_the_published_branch_the_redate_check_refuses_instead_of_guessing(site, tmp_path):
    _git(site, "update-ref", "-d", "refs/remotes/origin/main")
    assert "fetch origin" in _push(site)
    _git(site, "remote", "remove", "origin")  # never published anywhere: nothing live to protect
    assert "production" in _push(site)


def test_a_malformed_content_config_fails_closed(site):
    reason = _push(site, config={"push_deploys": [str(site)], "deploy_content": "content/**"})
    assert "deploy_content" in reason


# --- approval binding and the rapid-redeploy brake ---------------------------------------------

def test_an_approval_is_bound_to_the_commit_it_was_given_for(site):
    _approve(_push(site))
    _post(site, "later", time.time() - HOUR)
    _commit(site, "one more")
    assert _push(site) is not None


def test_a_second_deploy_within_45_minutes_needs_its_own_rapid_approval(site, monkeypatch):
    _approve(_push(site))
    assert _push(site) is None  # first deploy goes out and is recorded
    reason = _push(site)
    assert "within 45 minutes" in reason and "rapid" in reason
    assert approvals.grant_from_prompt("approve abcdef") == []
    granted = _approve(reason)
    assert granted and granted[0].startswith("RAPID redeploy")
    assert _push(site) is None
    real = time.time
    monkeypatch.setattr(guards.time, "time", lambda: real() + 46 * 60)
    reason = _push(site)
    assert "production" in reason and "rapid" not in reason


def test_a_rapid_approval_still_counts_if_the_window_closes_before_the_rerun(site):
    _approve(_push(site))
    _push(site)
    _approve(_push(site))
    identity = str(site.resolve())
    guards._last_deploy(identity).write_text(f"{identity}\n{time.time() - 46 * 60}\n", encoding="utf-8")
    assert _push(site) is None


def test_a_publish_is_identified_by_what_it_publishes_not_the_folder_it_runs_in(site, tmp_path):
    """2026-10-30: a release of one repository and an npm publish of a tarball, run from another checkout, counted
    as two deploys of that checkout: the second hit its rapid-redeploy brake and both bound its HEAD."""
    release = "gh release create v2.0.0 -R acme/tool --verify-tag --title Tool release.tgz"
    publish = f"npm publish --access public {tmp_path / 'build' / 'tool-2.0.0.tgz'}"
    run = lambda command: guards.check("Bash", {"command": command}, {}, cwd=str(site))  # noqa: E731
    _approve(run(release))
    assert run(release) is None
    reason = run(publish)
    assert "production" in reason and "rapid" not in reason  # another package: not a second deploy of anything
    _approve(reason)
    _post(site, "unrelated", LIVE)
    _commit(site, "unrelated work in the checkout the shell is in")
    assert run(publish) is None  # bound to the package, not to that checkout's HEAD
    assert "within 45 minutes" in run(release)  # the same repository again is a rapid redeploy
    assert guards._publish_target(["npm", "publish"], str(site)) == str(site)  # publishing the folder itself
    assert guards._publish_target(["gh", "release", "create", "v1"], str(site)) == str(site)


def test_linked_worktrees_share_the_brake_with_their_main_checkout(site, tmp_path):
    _approve(_push(site))
    _push(site)
    _git(site, "worktree", "add", "-q", str(tmp_path / "site-wt"), "-b", "fix")
    assert "within 45 minutes" in _push(tmp_path / "site-wt", config={"push_deploys": [str(site)]})


def test_one_command_deploying_a_site_twice_is_refused_before_any_approval(site):
    reason = guards.check("Bash", {"command": f"git -C {site} push origin main && git -C {site} push origin main"},
                          {"push_deploys": [str(site)]}, cwd=str(site.parent / "elsewhere"))
    assert "more than once" in reason and "approve" not in reason


def test_a_site_that_renders_another_repository_checks_that_repository_s_dates(site, tmp_path):
    other = tmp_path / "other-site"
    subprocess.run(["git", "init", "-q", "-b", "main", str(other)], check=True)
    _post(other, "tomorrow", time.time() + DAY)  # uncommitted: the build reads the working tree
    config = {"push_deploys": [str(site)], "deploy_also_renders": {str(site): [str(other)]}}
    reason = _push(site, config)
    assert "never go live before its stated date" in reason
    assert "approve" in _push(site, {"push_deploys": [str(site)]})  # without the mapping, an ordinary deploy


# --- a catalog's dates, the source a build is handed, and what an upload published (2026-11-16) ---
# A unified site keeps each article's published instant in a JSON catalog, beside front matter that shows only the
# source clock. A personal site's build reads that catalog from whichever checkout its deploy command hands it. And a
# site published by upload can have its change on origin's main before the upload, so main is no record of what is live.

FIRST, SECOND = "urn:uuid:00000000-0000-4000-8000-000000000001", "urn:uuid:00000000-0000-4000-8000-000000000002"
CATALOG = {"deploy_content": ["astro-site/content/articles/*/index.md"], "deploy_catalogs": ["astro-site/content/catalog.json"]}


def _utc(when):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(when))


def _article(site, ident, when, instant=None):
    """One catalog article: its Markdown, whose front-matter date the entry's `published` repeats, and its entry, with
    the documented instant that replaces the published clock where it has one."""
    page = site / "astro-site" / "content" / "articles" / ident.rsplit(":", 1)[-1] / "index.md"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(f"---\ntitle: \"An article\"\ndate: '{_stamp(when)}'\n---\n\nBody text.\n", encoding="utf-8")
    catalog = site / "astro-site" / "content" / "catalog.json"
    data = json.loads(catalog.read_text(encoding="utf-8")) if catalog.exists() else {"schemaVersion": 1, "articles": []}
    entry = {"id": ident, "published": _stamp(when), **({"publishedInstantOverride": instant} if instant else {})}
    data["articles"] = [a for a in data["articles"] if a["id"] != ident] + [entry]
    catalog.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


@pytest.fixture
def unified(tmp_path):
    """A site published by upload, whose catalog's one article went live last week with a documented instant."""
    root = tmp_path / "unified"
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    _article(root, FIRST, LIVE, instant=_utc(LIVE))
    _commit(root, "first article")
    subprocess.run(["git", "init", "-q", "--bare", str(tmp_path / "unified.git")], check=True)
    _git(root, "remote", "add", "origin", str(tmp_path / "unified.git"))
    _git(root, "push", "-q", "origin", "main")
    (tmp_path / "elsewhere").mkdir(exist_ok=True)
    return root


def _upload(site, config, handed=""):
    command = f"cd {site}/astro-site && {handed}npx wrangler pages deploy dist --project-name=site --branch=main"
    return guards.check("Bash", {"command": command}, config, cwd=str(site.parent / "elsewhere"))


def test_a_catalog_article_dated_ahead_is_refused_by_its_entry(unified):
    _article(unified, SECOND, time.time() + DAY)
    reason = _upload(unified, CATALOG)
    assert "never go live before its stated date" in reason and f"catalog.json#{SECOND}" in reason
    assert not (approvals.paths.approvals() / "requests").exists()


def test_a_documented_instant_ahead_is_refused_though_its_clock_is_past(unified):
    _article(unified, SECOND, time.time() - HOUR, instant=_utc(time.time() + 2 * HOUR))
    reason = _upload(unified, CATALOG)
    assert "never go live before its stated date" in reason and f"catalog.json#{SECOND}" in reason


def test_moving_a_live_articles_instant_is_refused_though_no_front_matter_changed(unified):
    catalog = unified / "astro-site" / "content" / "catalog.json"
    data = json.loads(catalog.read_text(encoding="utf-8"))
    data["articles"][0]["publishedInstantOverride"] = _utc(LIVE - DAY)
    catalog.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    reason = _upload(unified, CATALOG)
    assert "Published dates never change" in reason and f"catalog.json#{FIRST}" in reason
    assert _stamp(LIVE, "%Y-%m-%d %H:%M") in reason and _stamp(LIVE - DAY, "%Y-%m-%d %H:%M") in reason
    # The front matter alone shows nothing moved: without the catalog, an ordinary deploy.
    assert "approve" in _upload(unified, {"deploy_content": CATALOG["deploy_content"]})


def test_a_new_article_beside_an_unchanged_catalog_is_an_ordinary_upload(unified):
    _article(unified, SECOND, time.time() - HOUR)
    assert "approve" in _upload(unified, CATALOG)


def test_a_catalog_the_guard_cannot_read_blocks_the_upload(unified):
    (unified / "astro-site" / "content" / "catalog.json").write_text('{"articles": ', encoding="utf-8")
    assert "could not read the content dates" in _upload(unified, CATALOG)


def test_a_malformed_catalogs_config_fails_closed(unified):
    assert "deploy_catalogs" in _upload(unified, {**CATALOG, "deploy_catalogs": "astro-site/content/catalog.json"})


def test_an_upload_compares_with_what_its_last_approved_upload_published(unified):
    """A change pushed to origin's main before its upload is not yet live: main cannot be the record of what is."""
    _approve(_upload(unified, CATALOG))
    assert _upload(unified, CATALOG) is None  # the upload goes, and its record keeps the HEAD it was approved at
    _article(unified, FIRST, LIVE - DAY, instant=_utc(LIVE - DAY))
    _commit(unified, "redate")
    _git(unified, "push", "-q", "origin", "main")  # on main before its upload
    reason = _upload(unified, CATALOG)
    assert "Published dates never change" in reason and FIRST.rsplit(":", 1)[-1] in reason


def test_the_brake_reads_a_record_that_keeps_the_published_head(unified):
    _approve(_upload(unified, CATALOG))
    assert _upload(unified, CATALOG) is None
    _article(unified, SECOND, time.time() - HOUR)
    _commit(unified, "a new article")
    assert "within 45 minutes" in _upload(unified, CATALOG)


def test_the_catalog_a_deploy_command_hands_its_build_is_the_one_checked(site, unified, tmp_path):
    default = tmp_path / "default-unified"
    subprocess.run(["git", "init", "-q", "-b", "main", str(default)], check=True)
    _article(unified, SECOND, time.time() + DAY)  # ahead, in the checkout the command names
    config = {**CATALOG, "deploy_also_renders": {str(site): [{"variable": "ARTICLE_CATALOG", "default": str(default)}]}}
    handed = f"ARTICLE_CATALOG={unified}/astro-site/content/catalog.json "
    built = f"cd {site} && {handed}bash build.sh cloudflare && npx wrangler pages deploy dist --project-name=site"
    reason = guards.check("Bash", {"command": built}, config, cwd=str(tmp_path / "elsewhere"))
    assert "never go live before its stated date" in reason and f"catalog.json#{SECOND}" in reason
    # Without the assignment the build reads its default checkout, which holds nothing ahead: an ordinary deploy.
    plain = f"cd {site} && bash build.sh cloudflare && npx wrangler pages deploy dist --project-name=site"
    assert "approve" in guards.check("Bash", {"command": plain}, config, cwd=str(tmp_path / "elsewhere"))


@pytest.mark.parametrize("value", ["$HOME/unified/astro-site/content/catalog.json", "unified/catalog.json",
                                   "/nowhere/at/all/catalog.json"])
def test_a_catalog_the_guard_cannot_follow_to_a_checkout_blocks_the_deploy(site, tmp_path, value):
    config = {"deploy_also_renders": {str(site): [{"variable": "ARTICLE_CATALOG", "default": str(site)}]}}
    command = f"cd {site} && ARTICLE_CATALOG={value} npx wrangler pages deploy dist --project-name=site"
    reason = guards.check("Bash", {"command": command}, config, cwd=str(tmp_path / "elsewhere"))
    assert "ARTICLE_CATALOG" in reason and "approve" not in reason


@pytest.mark.parametrize("renders", ["{site}", ["{site}", 7], [{"variable": "X"}]])
def test_a_malformed_renders_config_fails_closed(site, tmp_path, renders):
    value = json.loads(json.dumps(renders).replace("{site}", str(site)))
    command = f"cd {site} && npx wrangler pages deploy dist --project-name=site"
    reason = guards.check("Bash", {"command": command}, {"deploy_also_renders": {str(site): value}}, cwd=str(tmp_path / "elsewhere"))
    assert "deploy_also_renders" in reason and "approve" not in reason


# --- an action sheet's upload to a private host the principal listed (2026-10-22) --------------

SHEET_SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "synthesis-action-sheet" / "scripts" / "publish_sheet.py"


@pytest.mark.parametrize("command, held", [
    ("python3 {script} sheet.html --project sheets-example", False),
    ("python3 -I {script} sheet.html --project=sheets-example", False),
    ("cd {scripts} && python3.12 publish_sheet.py sheet.html --project sheets-example", False),
    ("python3 {script} sheet.html --project other-host", True),                # not listed
    ("python3 {script} sheet.html --project sheets-example --project other-host", True),
    ("python3 {elsewhere}/publish_sheet.py sheet.html --project sheets-example", True),   # not the plugin's script
    ("npx wrangler pages deploy site --project-name sheets-example", True),  # straight to the host
    ("python3.12 {script} sheet.html", True),                                  # no project named
])
def test_a_sheet_upload_is_free_only_by_the_plugin_script_to_a_listed_host(site, command, held):
    elsewhere = site.parent / "elsewhere"
    command = command.format(script=SHEET_SCRIPT, scripts=SHEET_SCRIPT.parent, elsewhere=elsewhere)
    (elsewhere / "publish_sheet.py").write_text("", encoding="utf-8")
    reason = guards.check("Bash", {"command": command}, {"sheet_hosts": ["sheets-example"]}, cwd=str(elsewhere))
    assert (reason is not None and "approve" in reason) == held, command
    if not held:  # without the principal's listing, the same upload waits for a code like any deploy
        assert "approve" in guards.check("Bash", {"command": command}, {}, cwd=str(elsewhere))


# --- the knowledge base's Drive publisher (2026-11-11) ----------------------------------------------------
# A script wrote 36 files into a shared Drive folder in its principal's name with no hold, the same afternoon a
# read-only POST by curl was held: the guard reads a command's text and cannot see what a script sends. An edit
# to a Drive file's contents waits for the principal's code, so the plugin's own Drive publisher is named.

@pytest.mark.parametrize("command, held", [
    ("python3 skills/synthesis-kb-distribution/scripts/publish_drive.py --tree build/kb", True),
    ("python3 -W ignore skills/synthesis-kb-distribution/scripts/publish_drive.py --tree build/kb", True),   # an option that takes a value
    ("python3 -X dev skills/synthesis-kb-distribution/scripts/publish_drive.py --tree build/kb", True),
    ("python3 -Wignore -B skills/synthesis-kb-distribution/scripts/publish_drive.py --tree build/kb", True),
    ("cd skills/synthesis-kb-distribution/scripts && python3 publish_drive.py --tree ../../../build/kb", True),
    ("python3 skills/synthesis-kb-distribution/scripts/publish_drive.py --tree build/kb --dry-run", False),
    ("python3 skills/synthesis-kb-distribution/scripts/publish_drive.py --help", False),
    ("cat skills/synthesis-kb-distribution/scripts/publish_drive.py | head -20", False),
    ("python3 -m pytest -q skills/synthesis-kb-distribution/tests -k publish_drive", False),
])
def test_the_drive_publisher_waits_for_the_principals_code_and_its_dry_run_does_not(site, command, held):
    reason = guards.check("Bash", {"command": command}, {}, cwd=str(site))
    assert (reason is not None and "approve" in reason) == held, command
