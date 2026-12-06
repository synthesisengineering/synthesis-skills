# Account routing

`guards.check_account`, run by the PreToolUse hook before the send guard, so no approval
is ever spent on a call from the wrong account.

## Contents

- [The incident](#the-incident)
- [Why a gate and not a rule](#why-a-gate-and-not-a-rule)
- [What it does](#what-it-does)
- [Why the boundary is narrow](#why-the-boundary-is-narrow)
- [Design](#design)
- [Tests](#tests)
- [Browser profiles](#browser-profiles)
- [The account a site shows](#the-account-a-site-shows)

## The incident

THE INCIDENT (2026-09-11). A short calendar invitation to two client colleagues was
created through the personal-account calendar connector. It dispatched with a personal
address as organizer. Deleting the event does not unsend an invitation, and
suppressing the cancellation leaves a stale invite with no explanation. The cost is
reputational, it lands on the principal rather than the agent, and it cannot be
undone after the fact. Earlier, a brief had resolved to the wrong Gmail account
(2026-08-09): name the connector and the account explicitly.

## Why a gate and not a rule

The routing rule was written into the workspace instructions the same day. That is
necessary and demonstrably insufficient: three separate violations that week were of
rules already sitting on disk, unread at the moment of acting. The message guard exists
for the same reason on the send boundary. This is that boundary for calendar and mail
artifacts, one account layer up.

## What it does

When the session's working directory is inside a configured workspace, a call that
creates or changes an outward-facing artifact must act as that workspace's account (or one
of its aliases). Routed tools, matched on the tool's own name after the last `__`:
`create_event`, `update_event`, `delete_event`, `manage_event`, `respond_to_event`,
`manage_focus_time`, `manage_out_of_office`, `send_gmail_message`, `draft_gmail_message`,
`create_draft`, `update_draft`, `send_email`, `reply`, `forward`, `trash_message`,
`trash_thread`, `share_file`, `set_drive_file_permissions`, `manage_drive_access`, and
`send_message` when it addresses a mailbox or Chat space.

The account a call acts as is the first of `user_google_email`, `from_account`,
`from_email`, `account`, `user_email`, `sender` or `calendar` it carries (Apple Calendar
chooses the account by calendar name). A call with none acts as its connector's own
account, which is `account_routing.default_account` when configured; inside a workspace
bound to another account it is refused, naming the right account and the parameter to
pass. Reads are never routed, and outside every configured workspace nothing is.

## Why the boundary is narrow

This gate is about GOOGLE ACCOUNT IDENTITY. Every widening of it past that has been a
false positive, twice within an hour of being written:

  1. The first draft matched tool-name SUFFIXES, so `slack_send_message` matched `send_message`
     and every Slack send from a client workspace would have been blocked — the sanctioned
     agent-send lane included, which carries no Google account parameter and never will.
  2. The second draft matched terminal names exactly but kept a bare `send_message`, so
     one agent-messaging server's send_message — one agent session messaging another,
     nothing outward, no account at all — was blocked on its first live call.

A guard that blocks approved paths trains its own bypass, and that is a worse outcome than
the incident it was built for. So: names that are distinctively Google are gated
unconditionally; `send_message`, which three different servers use for three different
things, is gated only when its payload carries an addressee (the Gmail and Chat shapes).
Slack's boundary is synthesis-message-guard. Session-to-session messaging has no account
boundary to cross.

## Design

1. FAIL CLOSED on its own errors. An unreadable config blocks routed calls; it does not
   wave them through. A workspace with no account blocks routed calls there.
2. ZERO DEPENDENCIES. Stdlib only.
3. READ-ONLY CALLS ARE NEVER BLOCKED. Reading the personal calendar from a client
   workspace is legitimate and common (conflict checks). Only mutation is gated.
4. EMPTY AUTHORITY UNTIL CONFIGURED. With no workspaces configured the gate allows: it
   must not brick routine tool use.

## Tests

`tests/test_account_routing.py`: the incident shape, account-less calls, aliases and
display addresses, Apple Calendar by calendar name, the deepest workspace winning, `~`
and symlinked roots, reads, Slack and session messages left alone, an addressed
`send_message` on any server, a wrong-account send refused before any approval is filed,
and malformed or unreadable config failing closed.

## Browser profiles

`guards.check_browser`, for every `mcp__claude-in-chrome__*` call (2026-10-21; the principal's workspace rule had
been on disk since 2026-10-01).

THE INCIDENT. One Chrome extension serves every session on the Mac, and it acts in whichever browser any session
selected last. The extension reconnected with a new tab group on the profile another workspace's session had
picked, and a session kept working there for about 15 minutes, a public post included. The rule naming each
workspace's profile was already written; as with the calendar incident, a rule on disk was not read at the
moment of acting.

What it does, when `browser_routing.workspaces` maps the workspace the session started in to a device:

- `list_connected_browsers` always passes: it only lists.
- `select_browser` passes only for that workspace's device, and records the session, the sub-agent if one made
  the call, the call's id (the hook payload's `tool_use_id`) and the device as the extension's latest selection.
  Any other device, and `switch_browser` (which lets whatever browser the principal clicks connect), are refused.
- Every other browser call passes only when the agent making it, the session or a sub-agent of it, made the
  latest selection, to its device, and its own record shows that very call returned `Selected browser "..."`
  without an error. Another call's success never stands in for it: Claude Code writes its records as it goes, so
  until the call's own line and result are written in full, the selection waits (review round 1 of A42: an older
  success confirmed a newest call whose line was cut short). If an older saved selection has no call ID, select the
  workspace browser once. If the current client also omits the ID, stop retrying and report that to its maintainer. A
  selection by any other session of the same Claude home, or by another agent of the same session, to any device,
  re-arms the check, because the shared extension's browser or tab group may have changed. The record is read once
  per selection, from its last 8 MB.

A sub-agent selects for itself (A42, 2026-11-19: a sub-agent's selection succeeded, and the guard, reading its
session's transcript, refused its next browser call three times). Claude Code hands a sub-agent's hook its session's
id and transcript, with the sub-agent's own id as `agent_id`, and keeps the sub-agent's calls in a record of its own
beside the session's: `<session>/subagents/agent-<id>.jsonl`, a workflow's agents in `subagents/workflows/<run>/`. The
guard reads the sub-agent's selection there, so a session's selection never lets one of its sub-agents through, nor
one sub-agent's selection another. It looks in those two places alone, with one listing of the runs at most, no walk
and nothing deeper. It checks the resolved location of the agent's record and requires the session's
transcript in Claude Code's own folder of records (the Claude home the session runs from, else the one the harness's
environment names). A transcript outside that folder, or a record not found there, holds the sub-agent's browser
calls, before it selects and after, its listing apart; the hold tells it to hand the browser step back to the session
that started it. A payload that names a sub-agent and no transcript is held the same way where no Claude home is
configured; where one is, the seat check below refuses it first, as it refuses any session's payload that names no
transcript, saying it cannot tell which Claude home the call runs from. The main thread of an `--agent` session names
an agent type and no id: it is the session.

Teammates sharing the same browser extension should take turns on browser tasks, including when they run in one
process. Before returning to a task after another agent selected a browser, have its owner select the workspace's
browser again and wait for the result. The shared extension can change the active tab group between selections.

The workspace is the one recorded when the session started, so a session that changes directory keeps its
browser. Outside every mapped root, and with no `browser_routing`, nothing is checked. A malformed map or a
mapped root without a device blocks; so does an unreadable config.

What it cannot see: a change made in Chrome itself (the principal switching the extension's browser by hand),
and browsers driven by other harnesses' own browser tools. The selection is read from Claude Code's transcript;
elsewhere it never confirms, so the calls stay blocked.

Tests: `tests/test_browser_guard.py`, `tests/test_browser_subagents.py`.

### A seat signed in to another Claude account

Claude Code reaches only the browsers whose extension is signed in to its own Claude account and organization. A
Chrome profile whose extension is paired with another account (a work profile with the work account) is invisible to
every session of the default home, and today's rule would tell such a session to select a device it cannot see. So
that workspace is worked from a seat: Claude Code started with `CLAUDE_CONFIG_DIR` naming a configuration folder of
its own (`~/.claude-team`), signed in to that account, with the plugin installed there (`synthesis doctor` proves its
hooks before anyone signs in). Its entry names the folder in `claude_home`, and the folder counts as one of
`claude_homes` (references/config.md):

- Only sessions whose transcript lies in that folder's `projects` select the entry's device. Any other session, of
  the default home, the desktop app's agent mode, another Claude home or another harness, is refused that device
  wherever it runs: in the workspace, in another workspace whose entry names the same device, and outside every
  workspace. One started in the workspace is refused every browser call before it selects, its listing apart. Each is
  told to write the task to a file and send the seat its path with `synthesis msg`, the entry's `label` printed.
- The folder's sessions drive no other entry's device, and none from outside that workspace.
- Each Claude home the config names keeps its own latest selection (`approvals/browser-homes/`), since one account's
  extension pairing cannot move another's; every other session shares `approvals/browser.json`, as before. Within a
  home, another session's selection re-arms the check as above.
- A session's home is where the hook payload's transcript lies, read past any link and in any case, never a variable
  such as `CLAUDE_CONFIG_DIR`, which an agent's command can set. With a Claude home configured, a call whose payload
  names no transcript is refused, its listing apart; a `claude_homes` or `claude_home` that names no folder blocks
  every browser call, and a selection record that cannot be read shows no selection.
- Such a value drops no other folder from the guard or the sealed set: each value that names a folder stays guarded
  and sealed, with ~/.claude. While the config cannot be read at all, the guard keeps the folders the last config the
  hook read in full named (`approvals/claude-homes.json`, which only the hook writes) and each ~/.claude* folder in the
  home, and setup stages no sandbox file until the config reads in full.

A board task is another session's message, never the principal's approval: every send, upload and form save in the
seat waits for the principal's code, typed in the seat's own window. The guard runs only where the seat's hooks run, so a folder
whose hooks do not run has no guard at all, and no synthesis code runs at such a seat's start to say so: the doctor
fails that folder (the folder missing, the plugin missing or off there, its hooks not wired, or a settings layer it
reads, its organization's server-managed settings among them, turning hooks off), and a seat runs `synthesis doctor`
before it takes a task.

Tests: `tests/test_browser_seats.py`.

## The account a site shows

`guards._account_hold`, which `check_browser` asks once the profile is the right one (2026-11-13).

THE INCIDENT (2026-11-12). A work browser profile was signed in, on a site where an AI assistant is used, to the
principal's personal account. The agent found it and reported that the work could not be tested from there. It
was no limit on the work: it was a misconfiguration to bring to the principal, and nothing brought it. The right
profile can show the wrong account, and what is typed or uploaded there then goes into an account the workspace
does not own.

What it does, when the workspace's entry under `browser_routing.workspaces` has `accounts`:

- `accounts` maps a site to the workspace's address there: `{"assistant.example": "me@clientco.example"}`. A site
  covers the hosts under it, so one entry is all a site takes. A key may name the page of the site that shows
  the signed-in account (`"assistant.example/settings"`, `"assistant.example#settings"`,
  `"assistant.example/app?view=account"`); then only a read of that page or of one under it counts. A page's
  name ends where a name ends: `/settings` is `/settings/account` and `/settings?tab=1`, and not
  `/settings-archive`.
- **A call that puts something into a page of a named site waits:** `computer` with `type`, or with `key` unless
  every key pressed only moves, selects, copies, finds or reloads (Escape, Tab, the arrows and page keys, Home,
  End, F5, and `cmd` or `ctrl` with `r`, `c`, `a` or `f`); `form_input`, `file_upload`, `upload_image` and
  `javascript_tool`; alone or as a step of `browser_batch`, which waits whole. A script that only reads waits
  too: the guard cannot tell what a script does.
- **Going to the site, reading it and clicking on it never wait.** The account often shows only after a menu is
  opened, so a rule that held clicks could not always be satisfied. Signing in does not wait either
  (`request_credentials`, `autofill_credential`, `enter_verification_code`): that is how a profile comes to show
  the right account, and what those tools put in is approved in the password manager's own prompt.
- **The page a step acts on** is its tab's address in the newest list of tabs in the session's record, read as a
  browser reads it (a host in capitals or with a closing dot, a backslash for a slash, `https:` with no slashes),
  or the address a `navigate` step earlier in the same batch went to, where that names a host. A tab that no
  list in the record's last 8 MB names, and a tab a step sent `back`, `forward`, to a bare path or to a script,
  is on a page the guard does not know: a call that puts something there waits for a browser call that lists the
  tabs (a screenshot or a page read), in a call of its own.
- **What lets the call through:** the newest read that settles the question shows the workspace's address. A read
  settles it when it is the result of a page read (`get_page_text`, `read_page`, `find`) that ran on a tab of the
  site, is no error, and holds, before its list of tabs and apart from any address the call itself named, either
  the workspace's address and none of the principal's others, or one of the others without it. A page that shows
  both, as an account switcher does, settles nothing. A batch with a page read in it settles it too, when its
  steps ran on one tab and nothing after its first read can move a tab (a click, a key, a form's value, a script,
  a `navigate`): a batch's result names one tab, the one it ended on, so a menu opened and then read counts, and
  a read followed by a click does not. The principal's addresses are those the config names: `account_routing`'s,
  the same-day rule's `own`, and every workspace's `accounts`. The record is read once for a site in a call,
  however many steps act there.
- **Another of the principal's addresses is called what it is.** Where the key names the page that shows the
  account, the hold says that the profile is signed in to the site as that account, that this is a
  misconfiguration to tell the principal about now, with the profile and the site named, and that it is not a
  limit on the work and no reason to do the work somewhere else. Where the key names the site alone, a page may
  only mention the address, so the hold says what a read showed and puts the rest as a condition: if the profile
  is signed in as that account, it is a misconfiguration to tell the principal about; if the page only mentions
  the address, read the page that shows the signed-in account.
- **The doctor remembers it.** What the newest settling read showed is written to `approvals/browser-accounts.json`,
  by profile and site, when a call that puts something is judged and when a turn ends, one writer at a time.
  `synthesis doctor` warns (`browser accounts`) while that sight of a named site is not the account the config
  names now, naming the profile by its `label`, or by its workspace where it has none. The line clears when a
  session next reads the site and it shows that account.
- **The end of the turn asks too.** The reply check reads the turn's own lines the same way, and a turn that read
  another of the principal's accounts on a named site has its reply sent back once with the same words, whether
  or not a call was held ([reply-and-provenance.md](reply-and-provenance.md#a-site-signed-in-to-another-account)).
  In the incident no call was held: the agent read the page and stopped.
- **A sub-agent's call** is judged by its session's record, since its own calls and results are kept apart. Its
  hold says so: the session that started it reads the page.

A map of another shape (a value that is no address, a key that is no host name or holds a space, two keys for
one site or for a site and a host under it) blocks the workspace's browser calls until it is fixed.

What it cannot see: a browser. It knows only what a read brought into the record. So with a key that names the
site alone, a page that shows the workspace's address for another reason (a conversation that mentions it)
counts as showing the account, and a page that mentions another of the principal's addresses is taken for one
that shows it, which is why the hold then speaks in conditions; a key that names the account's page avoids both.
A page's text that runs the address together with the words beside it (`Accountme@clientco.exampleSign out`) is
not read as the address: `read_page` and `find` give each element its own line. An account shown only in a
picture is not read. An address the config does not name settles nothing. A tab that moved since its last
result is judged by where that result left it. A call through computer use on the desktop is not a browser
call. The record is read from its last 8 MB, so a long session is asked to read the account again.

Replayed over thirty days of recorded browser calls (2026-11-13), with the sites where an AI assistant is used
named for two workspaces: of 3,138 browser calls, 349 had a step on a named site. None of the 261 that only read,
pointed or went there was held. Of the 88 that put something into a page there, 22 came after a read that had
shown the workspace's account, and 66 came before any such read, in four sessions.

Tests: `tests/test_browser_accounts.py`.
