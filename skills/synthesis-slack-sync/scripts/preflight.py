#!/usr/bin/env python3
"""Slack sync preflight: resolve every read target from the sync config, fail closed.

Standard library only: the config is read with the plugin's YAML reader, `synthesis/yamlish.py`
(or as JSON when the file ends in .json).

A sync config carries two id-like fields per DM entry: ``id`` (the user id,
``U…``) and ``dm_id`` (the conversation id, ``D…``). Channels and group DMs
use ``id`` for the conversation, so a reader that reaches for ``id``
uniformly hands user ids to a conversation-read call — which resolves while
the account is active and turns into a phantom dead surface once the person
leaves, or returns quiet empties that read as "no traffic". The 2026-09-01
evidence: a careful reader with the config open, warned about the trap
minutes earlier, still derived every DM target as a user id.

Resolution therefore belongs in one place that fails closed. This script:

* emits the resolved-target table for the sync report (surface class, the
  one id a conversation-read call accepts, display name, resolved or
  unresolved with the reason) and a **prefix census** line, so a wrong
  derivation shows up as a wrong shape instead of quiet empties;
* validates the id prefix per class — ``C``/``G`` for channels and group
  DMs, ``D`` for DMs; a ``U``-prefixed id in a read set is never a target;
* emits the declared set the daily-rituals watermark status consumes
  (``--json`` / ``--out``: ``{"slack": ["C…", "D…"]}``, the file
  ``sync_watermark.py status --targets-from`` reads), derived at sync time
  and never hand-maintained;
* refuses an empty resolved set or a malformed config (exit 2), and exits 1
  when any declared target is unresolved so the sweep report must name it;
* reads ``principal_user_id``, the principal's own Slack member id, and prints
  it as the ``from:<@ID>`` that Step 2's search for the principal's own
  messages names. On 2026-11-19 a connector's ``from:me`` returned another
  person's message as the principal's newest: ``me`` is whatever account the
  connector searches as. A config that names no principal exits 1; a value
  that is no member id (``U…``, or ``W…`` on Enterprise Grid) exits 2.

    preflight.py --config .agents/slack-sync.yaml
    preflight.py --config .agents/slack-sync.yaml --json --out /tmp/declared.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root, which holds synthesis/
try:
    from synthesis.yamlish import load_mapping  # noqa: E402
except ImportError as exc:  # no runtime beside this copy; one that fails otherwise as it loads keeps its traceback
    print(f"{__file__} needs the synthesis runtime, which cannot be imported ({exc}), so nothing ran. Run it from the "
          "installed synthesis-skills plugin or a checkout of it", file=sys.stderr)
    sys.exit(2)

SURFACE = "slack"
CLASSES = (
    # (config key, class label, read-id field, accepted prefixes)
    ("channels", "channel", "id", ("C", "G")),
    ("dm_channels", "dm", "dm_id", ("D",)),
    ("group_dm_channels", "group-dm", "id", ("C", "G")),
)


MEMBER_ID = re.compile(r"[UW][A-Z0-9]{2,}")  # a Slack member id: U…, or W… on Enterprise Grid


class ConfigError(ValueError):
    """The config cannot be read as a declared set; nothing is guessed."""


@dataclass(frozen=True)
class Target:
    kind: str
    name: str
    read_id: str | None
    reason: str | None = None

    @property
    def resolved(self) -> bool:
        return self.read_id is not None


def _load_config(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    if path.suffix == ".json":
        try:
            payload = json.loads(text)
        except ValueError as exc:
            raise ConfigError(f"{path} is not valid JSON: {exc}") from exc
    else:
        try:
            payload = load_mapping(text, str(path))
        except ValueError as exc:
            raise ConfigError(str(exc)) from exc
    if not isinstance(payload, dict):
        raise ConfigError(f"{path} must be a mapping at the top level")
    return payload


def _conversation_context(path: Path) -> dict:
    """Index a single sweep's Slack conversation metadata. Never derive context from a link."""
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ConfigError("cannot read the Slack conversation context") from exc
    if not isinstance(rows, list) or not rows:
        raise ConfigError("expected a nonempty list of Slack conversation objects")
    index = {}
    for row in rows:
        cid = row.get("id") if isinstance(row, dict) else None
        if not isinstance(cid, str) or not re.fullmatch(r"[CDG][A-Z0-9]+", cid) or cid in index:
            raise ConfigError("expected one context per Slack conversation ID")
        index[cid] = row
    return index


def _sole_workspace(path: Path) -> str:
    """Require the complete, unfiltered workspace list from the same installation."""
    if path.suffix != ".json":
        raise ConfigError("expected the Slack workspace list as JSON")
    reply = _load_config(path)
    teams, page = reply.get("teams"), reply.get("response_metadata")
    if (reply.get("ok") is not True or reply.get("has_more", False) is not False
            or not isinstance(page, dict) or page.get("next_cursor") != ""
            or not isinstance(teams, list) or len(teams) != 1 or not isinstance(teams[0], dict)
            or not isinstance(teams[0].get("id"), str) or not re.fullmatch(r"T[A-Z0-9]{2,}", teams[0]["id"])):
        raise ConfigError("organization DMs require exactly one authenticated workspace on a complete page")
    return teams[0]["id"]


def _check_host(host, domain, config, row, kind, sole_workspace):
    if host == domain and not host.endswith(".enterprise.slack.com"):
        return
    enterprise = config.get("slack_enterprise_domain")
    team = config.get("slack_workspace_id")
    if (not isinstance(enterprise, str) or host != enterprise.strip().lower()
            or not re.fullmatch(r"[a-z0-9-]+\.enterprise\.slack\.com", host)):
        raise ConfigError(f"the {kind} permalink must be a message in the configured Slack workspace")
    flag, other = ("is_im", "is_mpim") if kind == "dm" else ("is_mpim", "is_im")
    if (not isinstance(team, str) or not re.fullmatch(r"T[A-Z0-9]{2,}", team)
            or (sole_workspace is not None and sole_workspace != team)
            or row.get(flag) is not True or row.get(other, False) is not False):
        raise ConfigError("Enterprise links need slack_workspace_id and matching --conversation-context for each DM")
    context = row.get("context_team_id")
    if context == team:
        return
    org = config.get("slack_shared_dm_enterprise_id")
    if (not isinstance(org, str) or not re.fullmatch(r"E[A-Z0-9]{2,}", org) or context != org
            or row.get("enterprise_id", org) != org or row.get("is_org_shared") is not True
            or row.get("is_shared") is not True or row.get("is_ext_shared", False) is not False
            or sole_workspace is None):
        raise ConfigError("verify the DM workspace or supply the approved shared DM organization and --workspace-context")


def resolve_targets(config: dict, *, dm_links=(), group_dm_links=(), context=None, sole_workspace=None) -> list[Target]:
    """Resolve configured targets and verified conversation links found in this sweep."""
    targets: list[Target] = []
    excluded = set()
    unidentified_exclusions = set()
    for key, kind, field, prefixes in CLASSES:
        entries = config.get(key) or []
        if not isinstance(entries, list):
            raise ConfigError(f"{key} must be a list of entries")
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise ConfigError(f"{key}[{index}] must be a mapping, got {type(entry).__name__}")
            name = str(entry.get("name") or entry.get("id") or f"{key}[{index}]")
            if entry.get("active") is False:
                inactive_id = str(entry.get(field) or "").strip()
                if inactive_id.startswith(prefixes):
                    excluded.add(inactive_id)
                else:
                    unidentified_exclusions.add(kind)
                continue
            raw = entry.get(field)
            if raw is None or not str(raw).strip():
                targets.append(Target(kind, name, None, f"no {field} in the config entry"))
                continue
            read_id = str(raw).strip()
            prefix = read_id[:1].upper()
            if prefix == "U":
                targets.append(Target(kind, name, None, f"{field} {read_id} is a user id, not a conversation id"))
            elif prefix not in prefixes:
                targets.append(Target(kind, name, None,
                                      f"{field} {read_id} has prefix {prefix}, expected {' or '.join(prefixes)}"))
            else:
                targets.append(Target(kind, name, read_id))
    if dm_links or group_dm_links:
        domain = config.get("slack_workspace_domain")
        if not isinstance(domain, str) or not domain.strip():
            raise ConfigError("slack_workspace_domain is required to verify discovered DM permalinks")
        seen = {target.read_id for target in targets} | excluded
        for kind, links, prefixes in (("dm", dm_links, ("D",)), ("group-dm", group_dm_links, ("C", "G"))):
            for link in links:
                try:
                    url = urlsplit(link)
                except ValueError as exc:
                    raise ConfigError("invalid Slack message permalink") from exc
                match = re.fullmatch(r"/archives/([CDG][A-Z0-9]+)/p[0-9]{16}/?", url.path)
                if url.scheme != "https" or not match or not match[1].startswith(prefixes):
                    raise ConfigError(f"the {kind} permalink must be a message in the configured Slack workspace")
                conversation = match[1]
                _check_host(url.netloc.lower(), domain.strip().lower(), config, (context or {}).get(conversation, {}),
                            kind, sole_workspace)
                if conversation in seen:
                    continue
                if kind in unidentified_exclusions:
                    raise ConfigError(f"cannot verify a new {kind} while an inactive entry lacks its conversation ID")
                seen.add(conversation)
                targets.append(Target(kind, "discovered this sweep", conversation))
    return targets


def principal(config: dict) -> str | None:
    """The principal's own member id, or None when the config names none. A value that is no member id is refused,
    since nothing is guessed: a quoted mention, a conversation id or `me` would each search as someone else."""
    raw = config.get("principal_user_id")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    value = raw.strip() if isinstance(raw, str) else None
    if value is None or not MEMBER_ID.fullmatch(value):
        raise ConfigError(f"principal_user_id {raw!r} is not a Slack member id (U…, or W… on Enterprise Grid)")
    return value


def census(targets: list[Target]) -> str:
    counts: dict[str, int] = {}
    for target in targets:
        if target.resolved:
            counts[target.read_id[:1].upper()] = counts.get(target.read_id[:1].upper(), 0) + 1
    unresolved = sum(1 for target in targets if not target.resolved)
    parts = [f"{counts[p]} {p}" for p in sorted(counts)]
    parts.append(f"{unresolved} unresolved")
    return "census: " + " / ".join(parts)


def declared_set(targets: list[Target]) -> dict[str, list[str]]:
    return {SURFACE: [target.read_id for target in targets if target.resolved]}


def render_table(workspace: str, targets: list[Target], who: str | None = None) -> str:
    lines = [f"# Slack preflight — workspace {workspace}", "",
             "| class | read id | name | status |", "|---|---|---|---|"]
    for target in targets:
        status = "resolved" if target.resolved else f"UNRESOLVED — {target.reason}"
        lines.append(f"| {target.kind} | {target.read_id or '—'} | {target.name} | {status} |")
    lines.extend(["", census(targets)])
    if who:
        lines.append(f"principal: {who} — search the principal's own messages as from:<@{who}>")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", required=True, help="path to .agents/slack-sync.yaml")
    parser.add_argument("--json", action="store_true", help="print the declared set as JSON instead of the table")
    parser.add_argument("--out", help="also write the declared set JSON to this file (sync_watermark.py status --targets-from)")
    parser.add_argument("--dm-link", action="append", default=[], help="message permalink from this workspace's direct-message discovery")
    parser.add_argument("--group-dm-link", action="append", default=[], help="message permalink from a result identified as a group DM")
    parser.add_argument("--conversation-context", type=Path, help="JSON list of Slack conversation objects for Enterprise links")
    parser.add_argument("--workspace-context", type=Path, help="complete Slack workspace listing for approved organization DMs")
    args = parser.parse_args(argv)

    try:
        config = _load_config(Path(args.config).expanduser())
        context = _conversation_context(args.conversation_context.expanduser()) if args.conversation_context else None
        team = _sole_workspace(args.workspace_context.expanduser()) if args.workspace_context else None
        targets = resolve_targets(config, dm_links=args.dm_link, group_dm_links=args.group_dm_link,
                                  context=context, sole_workspace=team)
        who = principal(config)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    resolved = [target for target in targets if target.resolved]
    if not resolved:
        print("error: no read target could be resolved from the config; the sweep is refused "
              "rather than reported as a quiet day", file=sys.stderr)
        if targets:
            print(render_table(str(config.get("workspace") or "?"), targets), file=sys.stderr)
        return 2

    declared = declared_set(targets)
    if args.out:
        out = Path(args.out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(declared, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(declared, indent=2))
    else:
        print(render_table(str(config.get("workspace") or "?"), targets, who))
    unresolved = [target for target in targets if not target.resolved]
    if unresolved:
        print(f"{len(unresolved)} declared target(s) unresolved — report each one in the sync report; "
              "never as unreadable, never as a config defect", file=sys.stderr)
    if who is None:
        print("principal_user_id is missing: the search for the principal's own messages needs their Slack member id, "
              "as from:<@ID>; never from:me, which names whatever account the connector searches as", file=sys.stderr)
    return 1 if unresolved or who is None else 0


if __name__ == "__main__":
    raise SystemExit(main())
