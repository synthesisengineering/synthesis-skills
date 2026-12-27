"""The waiting skill's usage lines show each option as the command applies it when the option is left out.

Review round 1 of 5.8.0 (2026-11-12): the line for `synthesis wait note` showed `[--for 2h]` while a note with no
`--for` is held 30 minutes, as every other form's line says.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "synthesis-waiting" / "SKILL.md"


def _held(*bound):
    """How long a note is held, in the command's own words."""
    done = subprocess.run([sys.executable, "-m", "synthesis", "wait", "note", "the build", "--by", "a background task", *bound],
                          capture_output=True, text=True, cwd=ROOT, timeout=30, env={**os.environ, "SYNTHESIS_SESSION": "S-usage"})
    assert done.returncode == 0, done.stderr
    return re.search(r", for (.+), woken by ", done.stdout).group(1)


def test_every_usage_form_shows_the_bound_a_wait_takes_when_none_is_given():
    usage = re.search(r"## The commands\n+```bash\n(.*?)```", SKILL.read_text(encoding="utf-8"), re.S).group(1)
    shown = dict(re.findall(r"^synthesis wait (\w+)\b.*\[--for (\S+)\]", usage, re.M))
    assert shown.pop("checks") == "3h"  # its own, held below
    assert set(shown) == {"message", "file", "run", "note"}
    assert {form: _held("--for", bound) for form, bound in shown.items()} == dict.fromkeys(shown, _held())


def test_the_usage_lines_are_the_commands_own_and_show_every_form_it_takes():
    """2026-11-12: `synthesis wait clear` joined the command. The skill's usage block is where a seat learns a form
    exists, so it shows the forms the command takes, each as the command's own usage writes it."""
    from synthesis import wait
    usage = re.search(r"## The commands\n+```bash\n(.*?)```", SKILL.read_text(encoding="utf-8"), re.S).group(1)
    shown = [line for line in usage.splitlines() if line.startswith("synthesis wait ")]
    assert shown == [line.strip() for line in wait.__doc__.splitlines() if line.strip().startswith("synthesis wait ")]
    refused = subprocess.run([sys.executable, "-m", "synthesis", "wait", "no-such-form"], capture_output=True, text=True, cwd=ROOT,
                             timeout=30, env={**os.environ, "SYNTHESIS_SESSION": "S-usage"})
    assert refused.returncode == 2 and "choose from" in refused.stderr, refused.stderr
    assert {line.split()[2] for line in shown} == set(re.findall(r"\w+", refused.stderr.split("choose from")[1]))


def test_a_watch_of_checks_lasts_three_hours_when_no_bound_is_given(monkeypatch):
    from synthesis import wait
    held = []
    monkeypatch.setattr(wait, "_watch", lambda session, what, until, seconds, every, *rest, **more: held.append((seconds, every)) or 0)
    assert wait.main(["checks", "https://github.com/org/app/pull/7"], "S-usage") == 0 and held == [(3 * 3600, 30)]


def test_a_retry_is_never_put_to_the_principal_and_each_form_says_what_it_prints():
    """The principal, 2026-12-26, on being asked several times a day whether to run a build again that GitHub had given no
    Mac: "Obviously, I want the software to be shipped, so what other answer could I possibly give?\""""
    rule = next(line for line in SKILL.read_text(encoding="utf-8").splitlines() if line.startswith("10. "))
    for words in ("never the principal's decision", "never ask about it", "`synthesis wait checks <address>`", "--failed`", "needs no code"):
        assert words in rule, words
    page = (SKILL.parent / "references" / "commands.md").read_text(encoding="utf-8")
    from synthesis import wait
    forms = {line.split()[2] for line in wait.__doc__.splitlines() if line.strip().startswith("synthesis wait ")}
    assert forms <= set(re.findall(r"^- `wait (\w+)`", page, re.M)), page
    assert "every check passed" in page and "started again" in page and "1 from `wait checks`" in page
