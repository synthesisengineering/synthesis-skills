"""R8: budgets that make machinery regrowth a failing build, and hook latency."""

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# Ceilings at the measured size once every verdict was applied and duplication removed (2026-10-06):
# set first at 5,000 and 20,000 before the code evaluation measured what carries real value.
# Raised to 5,170 and 20,320 for the approval-provenance layer that closed the M5 self-approval
# defect (2026-10-06), after removing every duplicate found; then by 20 and 17 lines for one-line
# flow collections in the YAML reader (the inbox rules use them), which let every skill drop PyYAML
# while the skills' own scripts shrank by as much as they grew. The plugin rose 10 more in 5.0.2: setup's
# recognition of unedited 4.x-installed organization skills, and release reporting what it matched,
# after pyflakes found nothing left to remove. 5.0.3 adds 41 to both for three things Rajiv asked for on
# 2026-10-06: the once-per-release upgrade note (25), calendar writes that email no one (9) and a repository
# naming itself (7). 5.0.4 adds 18 to both so a session still on an older plugin can no longer switch the
# stable runtime back (a defect found live that day), after the three version parsers became one.
# 5.0.5 adds 10 to the core (the doctor reaps each harness CLI's whole process group) and 55 to the plugin:
# those 10, a bytecode guard ahead of the first local import in 35 scripts (38; Muse refuses a bundle with
# stray __pycache__), the repo guard's atomic report (2) and autopilot's JSON status (5).
# 5.0.7 adds 50 to both for fixes other sessions reported from 2026-10-07 to 10-13: board delivery that marks
# read only what it shows and can re-show a cut message (22), the upgrade note for sessions recorded before
# versions were kept (11), a write guard that tells a read from a write (9), HTML link targets counting as
# branding in the send guard (4) and a doctor that says "cannot tell" for a CLI or trust state it cannot read
# (4). A scan for unreferenced definitions and repeated blocks across the core found nothing to remove.
# 5.0.8 adds 146 to the plugin: the decision packet's reading path Rajiv asked for on 2026-10-08 (153: changes
# against a reviewed baseline, HTML messages as their words, material shown once, a handled list, reading-burden
# checks), the message reader's three gaps (56) and the meeting window's in-progress hold (5, after two shared
# helpers recovered 5), less the reader's unused sandbox runner (73), the meeting config's April migration
# hint (8) and two unreferenced definitions (4). A plugin-wide scan found nothing else unreferenced. Then 18 more
# so saved meeting transcripts never keep a Docs image's access key (reported the same day).
# 5.0.9 adds 320 to both for Rajiv's 2026-10-13 rulings: approval on every channel, recognized by what a call does,
# and send windows (synthesis/sends.py 220, guard wiring 61, `synthesis sends` 29, the window note in the hooks 8),
# and the Docs image key as a built-in credential (2). The preferred-names check came in at zero net.
# 5.0.10 adds 3 so a read-only script may import the window and approval code; writing calls stay refused.
# 5.0.11 adds 44 so `synthesis sends open` itself refuses an agent without the principal's granted code (a
# global option before `sends` slipped past the guard alone), whatever order its options take; help needs no code.
# 5.0.12 adds 40 for four defects a project session reported: the register scan reads the message (and $(cat
# file) bodies), not file names; approvals bind where a command runs; untaken codes are named; parsed redirects.
# 5.0.14 adds 144 for defects reported 10-13 and 10-14: a Python script judged by what it writes, not what it
# quotes (about 50); file-edit tools kept out of approvals and windows; heredoc, JSON and rewritten bodies read
# right; global options and help in posting commands.
# 5.0.15 adds 331 to the core (338 to the plugin) after a project session's data-loss incident on 2026-10-20: the
# shared-checkout journal and claims log (synthesis/checkout.py, about 230), release and claim checks, journal and
# index commands in the CLI (about 60), claims checked when a file is written (about 40), and wiring.
# 5.1.0 adds 45 to the core and 960 to the plugin. The plugin's share is the action sheet Rajiv asked for on
# 2026-10-19 (build_sheet.py 510 and record_actions.py 401, importing the packet's engine rather than copying
# it). The core's: declared mailboxes left unread past their cadence counted at every session start (31; an
# audit found one workspace's account ten days unread with nothing reporting it), worktree retirement after a
# squash merge the team edited further and past pytest's cache (10), approval codes read only in the issued shape and never inside a
# harness block (3), and the doctor checking action sheets (1).
# 5.1.1 adds 95 to the plugin (the core is unchanged): dry runs that write nothing in onboarding (workspace.py 37,
# setup.py 9), the message reader's stale-store check and Recently Deleted attribution (47), and wrapped list items
# in the packet's Markdown view (2). A search for unreferenced definitions and repeated bodies found nothing.
# 5.1.3 adds 59 to the plugin (the core's two edits change no line count): sends to an existing iMessage or SMS chat,
# group included, named by exactly its members, under the same approval (messages_send.py 47, members resolution
# and the shared send path), and watched chats in the reader (12), for a trip group the principal asked agents to
# post logistics to and monitor.
# 5.1.4 adds 118 to the core and 178 to the plugin for five defects other sessions reported from 10-20 to 10-22.
# The core's: browser calls held to the Chrome profile of the session's workspace, after that session's own
# confirmed selection (guards.py 96 net, after account routing's workspace lookup became shared; a public post had
# gone out from the wrong profile); a folder claimed by name alone covering its files, and handoff's READY reading
# every claimed file again (board.py 15, project.py 6; READY had been printed over nine staged files); and the Docs
# image key's second host in the commit check (1). The plugin's beyond that: the Slack thread checker reading the
# listed transcript layout and refusing one it cannot read (46), a watermark target checked as one id (11), and the
# second image host in the meeting verifier (3).
# 5.1.5 adds 157 to both (guards.py only) so a send made by computer use or in a browser waits for the code, after a
# WhatsApp photo went out on 10-22 with none asked for and 45 days of transcripts showed 11 unguarded browser sends:
# the section's comment and tables (messaging apps by bundle id with their line-break key, app names, tool and key
# sets, the sending-summary pattern) 34; recognizing the tools on any server, browsers included, 12; reading each
# call's clicks, keys, typed text and menu paths, browser steps and form values included, 29; the `messaging_apps`
# key 9; app names and each session's recorded grants 10; Return and send shortcuts per app 12; the check itself
# (register scan, window, approval and the hold's instructions) 47; wiring in check(), guarded() and the signature
# rule 4. The click names were listed once instead of twice.
# 5.1.6 adds 153 to the plugin (the core is unchanged), from the principal's ruling of 2026-10-22: iMessage and SMS
# photos sent under the same approval, bound to the photo's hash, with the transport's size and change-time check
# and a caption that fails after its photo reported as uncertain (messages_send.py 51), and the WhatsApp prefill that
# opens an existing chat with the approved text for the principal to send, found by number or linked id (102).
# 5.1.7 adds 4 to both: an RSVP's comment fields left out of the signature-link check, since they render as plain
# text (the field set and its comment 3, the joined text it reads 1); the browser refusal's wording changes no count.
# 5.1.8 adds 19 to the core and 189 to the plugin, from the principal's rulings of 2026-10-22: a private host for
# action sheets on Cloudflare Pages behind Access, whose uploads by the sheet's own script need no code, and a sheet
# that keeps working with no hosting account at all. The core's: the publish script recognized as a deploy, and its
# path (2); the `sheet_hosts` check that frees only that script's upload to a listed project (16) and its use among
# the deploy targets (1); a versioned interpreter such as python3.12 counting as its interpreter changes no count.
# The plugin's beyond that, publish_sheet.py 170: usage 18, imports and the engine's path 18, constants and the
# no-index, no-cache, no-referrer headers 9, its three outcomes 12, the gate probe that never follows a redirect,
# with the system CA retry, 24, the gate test 11, the page rebuilt from the filed spec 12, the upload 23, the order
# of the checks 19, the command line 24.
# 5.1.9 adds 94 to the core and 96 to the plugin. The core's (guards.py): a browser page on a messaging site counts as
# that messaging app, after a session found on 2026-10-22 that Return in a Google Chat compose box went out with no
# code. The transcript's tail read once and shared with the browser guard, a file gone mid-read counting as
# unreadable (19, less 5 in `_last_selection`); the sites with their line-break keys, and the tab-list pattern, 15; a
# page's site 14; the newest tab list a browser call printed, its call found by id so a shell printing a transcript
# cannot move the page, 24; the pages a call acts on, navigate steps included, 17; their use in the send check 1. And
# doctor.py 9: filed pages found by their generator's marker as well as by name, since sheets are named from their
# titles and no filed sheet had been checked. The plugin's 2 more: the sheet host's gate probe names its user agent (the constant and why), since Cloudflare answered
# 403 to urllib's on the first upload.
# 5.1.11 adds 3 to both (guards.py): every RSVP waits for the code again, after an accepted RSVP with notifications
# off went out unasked on 2026-10-23 through the quiet-calendar exemption (the RSVP test 1, the joined condition 1,
# the docstring's reason 1).
# 5.1.12 adds 77 to the plugin (the core is unchanged), for three gaps other sessions reported on 2026-10-26:
# thread_checker.py 24, listing every message in a section of threads read, at any indent, linked or bare, and never
# a table row; sync_watermark.py 33, a local message store's watermark needing its reader's coverage and stopping at
# its through; local_messaging.py 20, a quit WhatsApp counting as stale at once.
# 5.1.13 adds 3 to the plugin (local_messaging.py), after a session found on 2026-10-27 that a followed WhatsApp
# Channel's posts held every window as gaps: a community read as a group 1; a row's chat known before attribution, so
# exclusion runs first 0 (the old exclusion moved up); the Channel rule and its reason 2.
# 5.1.14 adds 17 to the core and 19 to the plugin, after an action sheet on 2026-10-27 asked the principal to run the
# rituals of a workspace the ritual config already marked as worked occasionally (`quiet_after_days`, his 09-02
# ruling), because the session line counted it as owing a weekly review and nothing read that setting. rituals.py:
# the setting checked as a whole number of days 2; such a workspace owes no weekly review 3; `quiet`, its days
# without a ritual record once past the limit, 9; the session line counting it among the other workspaces, with
# how many are quiet too long, 3. ritual_state.py 2: the summary's quiet days, in its record and its text.
# And 2 more to the plugin (build_packet.py): raw HTML told from a shell placeholder, the tag names on their own
# line 1 and the comment saying what counts 1, after a calibration packet could not be built on 2026-10-27.
# And 8 more, after the principal found that packet's page confusing and asked why it went out as a claude.ai
# artifact: build_packet.py 4, a blind row refused with a recommendation 3 and an all-blind packet built
# without one 1; publish_sheet.py 4, the packet engine imported 1, a packet rebuilt by it 1, and the
# docstring's reason 2.
# 5.1.15 adds 43 to both, for three board reports of 2026-10-27. sends.py 30: a window's planned sends (the limit and
# its reason 2, read from the command 1, kept in the request 1, required 2, spent and settled, the last closing it, 13,
# a window without them covering none 1, the count left in its description 2); shared-document edits held for the
# code, after an agenda line went out with none (the reason 2, the tools 5, their channel 1). guards.py 12: a register
# rule scoped to channels, after a line fit only for scheduling went out on Jira answers (the scope 2, the channels
# passed in 3), a document's own line breaks 0 (in the same line); each window send settles the window 3; a window the
# command would refuse is refused before the principal is asked for a code 4. cli.py 1: `--sends`.
# 5.1.16 adds 54 to both, after a series moved to a new hour on 2026-10-27 revived a meeting canceled at the old
# hour, double-booked on an accepted one, and nobody read the day back. guards.py 14: a call that deletes an event or
# sets its time or recurrence asks, in its approval text, for the occurrences from today through the next three (the
# text 4 and its reason 1, the test 4, its use 1, spacing 4). reply_check.py 40: a calendar write this turn that no
# calendar read followed sends the reply back once (the write and read patterns 2, the turn read from the
# transcript's tail with what each call did 33, the reply naming the writes 4, json imported 1).
# 5.1.17 adds 1 to both (checkout.py): the reason `synthesis index set` commits as "Update docs", after a session
# found on 2026-10-27 that its message named the project and field, against the principal's commit-message rule.
# 5.1.18 adds 130 to the core and 204 to the plugin, for two board reports. Codex sessions could neither claim nor
# post, because Codex's sandbox could not write the state folder, which also holds approvals and send windows; the
# principal chose on 2026-10-30 to give the board its own folder and let the sandbox write only that. paths.py 14:
# the board's folder and its reason 4, the names it took from state/ 1, those left behind found 3, spacing 6.
# install.py 43: every install merges what an older release left in state/ (the call, and a failure printed rather
# than blocking a session start, 4); the merge, because the older release's own session-start hook can switch to
# this one without moving anything (its reason 6, the walk 9), free names moved 4, folders entry by entry 5, logs
# appended 3, a session in both places keeping both copies' claims 6, the rest archived, never deleted, 2, spacing
# 4. hook.py 7: the first hook that finds the board in the old place merges it (the check costs seven lstat calls).
# doctor.py 53: a Codex config that does not grant the board fails, and so does a grant over the state folder (the
# check 16; the folders the config grants, from the older writable roots while `sandbox_mode` is set, else from the
# permissions profile in use through `extends`, 17; a TOML array's strings read 4); the board still in the old place
# warns 7; the checks run 1; spacing 8. guards.py 10: the board is written only through the CLI, since a session file edited by
# hand can drop another session's claims (the roots' docstring 1, the refusal naming the CLI 2 and its reason 1,
# spacing 2, the file-tool and shell refusals 4). And a wildcard claim, after a session found twice (2026-10-28 and
# 29) that `meeting-preps/2026-11-02-*` covered none of the files inside the folders it matched while handoff printed
# READY: board.py 2, a claim covering everything beneath what it names unless that is an existing file (the docstrings
# 2; the rule changed in its one line); project.py 1, git asked about the folder above a pattern held with "/**".
# The plugin's 74 more (setup.py): Codex's config granting the board (the line finder 11; the overlay's step 7;
# through the permissions profile in use, which Codex 0.166 reads unless `sandbox_mode` is set, 28, and that
# profile's name 1; through the older writable roots while it is set 17; the marker 1; the docstring 1; spacing 6),
# and the board's folder made first, since the sandbox may write inside it but never create it, 2.
# 5.1.19 adds 2 to both (install.py), after the 5.1.18 move on 2026-10-30 blanked a session's project, folder and
# briefing: the release script's own claim had written a fresh record first, and the newer copy won whole. The newer
# copy now wins field by field, never with an empty value, 1; a session's start is the earlier of the two, 1.
# 5.2.0 adds 592 to the core and 616 to the plugin, for the principal's request on 2026-10-30 to keep every agent
# conversation, with its models, in synthesis, portable across harnesses: Claude Code had been deleting its transcripts
# after 30 days, Codex keeps its own format and Muse an event log. sessions.py 501: its reason 11 and imports 11; the
# limits, the injected-text prefixes, the rows to skip and the project line, with their reasons, 19; masking secrets
# with the commit check's patterns 12, applied to every field 8, injected text told apart 2, the workspace from the
# folder 9, times in one form 8, the archive's folder 2; a session's export state 117 (the class 2, its state read
# 9, text kept once 9, text and media from a message 18, media once by hash 14, long text once per workspace 10, each
# record with its project, times and blobs 22, segments and the offset saved 26, spacing 7); the three harnesses'
# formats: Claude Code 47, Codex 41, Muse 29 (its prompts are accepted intents), the table 1; a session's identity 7
# and folder 19; the export 29, the transcripts to read 7, every one 17; reading: the catalog 6, records with their
# full text 19, the recent conversation 12, search 5, a readable line 10;
# spacing 54. cli.py 40: `synthesis sessions` 25 and its arguments 13, spacing 2. project.py 16: resume shows the
# project's latest prompts and replies from any harness, 13, its call 1, spacing 2. doctor.py 17: Claude Code
# transcripts kept a year or more, 14, its use 1, spacing 2. guards.py 13: only the exporter writes the archive (the
# root 2, the reason 2, the refusal shared with the board's 9). paths.py 5: the archive's folder. The plugin's 24 more
# (setup.py): Claude Code keeps transcripts 3,650 days unless the person set a period, 20, its call 2, spacing 2.
# 5.3.0 adds 216 to both, for the principal's ten rulings of 2026-10-30 on keeping agent conversations (R10.1 to
# R10.5). sessions.py 163: the reason in the docstring 3 and the subprocess import 1; the kinds that leave the Mac,
# with their reason, 3; the injected prefixes measured that day 3 and another session's message 1; a prompt told
# apart from a brief or a reviewer's copy, 7; the Claude Code and Codex adapters using it 6 (Codex's child threads
# named 4, the sub-agent flag 2); workspace folders listed once 7, so the folder lookup shrinks by 5, and a Claude
# Code project folder matched to its workspace 9; placement following a sub-agent's parent 8, its working folder kept
# 1; workflow journals skipped 1; Codex's archived sessions read too (139 had been missed) 1; the archive moved aside
# for a rebuild 8; the catalog reading other Macs' synced
# sessions 7; a cited record with its neighbors 3; the sync: the configured repos 5, git 2, sync 8, a workspace's
# commits, pull and push 33, a session's synced files rewritten whole 28; the section heading 1; spacing 22. cli.py
# 17: `sync`, `--rebuild`, `--seq` and `--json` 13, their arguments 4. doctor.py 29: each sessions repo cloned, synced
# within two days and under 3 GB, 24, its call 2, the datetime import 1, spacing 2. project.py 7: handoff syncs the
# conversations and is not ready while one is behind.
# 5.3.1 adds 79 to both, 16 of them (sessions.py) from reading 5.3.0's output on 2026-10-30: `show d20ab7c4` matched 274
# sessions, because a sub-agent's id starts with its parent's, so every citation of a session with sub-agents was
# ambiguous; the id resolved to the exact or main session 10 (its reason 3, the lookup 5, spacing 2); a Claude Code
# sub-agent's role and parent 2; and a project read only from the session-start hook's own text, after a test
# fixture's line named a project this session never worked on: the hook's sources and why 3, the check 1. It adds
# 12 more, after an export from one session and a rebuild ran into the archive at once that day: one export at a
# time on a Mac (sessions.py 15: the lock beside the archive and why 3, taking it 4, a busy archive read as it is by
# a resume 2, the rebuild inside it 2, the export's body apart from the lock 3, the fcntl import 1), the CLI reading
# the move from the export -3. And 35 more (sessions.py), after `synthesis resume` run inside Codex's sandbox on
# 2026-10-30 showed only what other sessions had exported, and the new lock would have shown nothing: a read-only
# view of what each harness recorded since the last export 27 (its reason 2, reading without writing 18, a line
# still being written or unreadable 5, spacing 2), recent adding it when the export could not run 6, the lock that
# cannot be opened reported instead of raised 2. And 16 more (sessions.py) so two sessions handing off or closing
# the day together take turns instead of colliding in a sessions repo's index: one writer lock as its own context
# 17 and its reason 3, sync holding it 3, the export's own copy of the lock removed -10, the contextlib import 1,
# spacing 2.
# 5.3.2 adds 13 to both (sessions.py), from the first sync of history on 2026-10-30, which the commit check refused
# for two workspaces: masking with exactly what the check refuses, the principal's tier-0 list loaded as the check
# loads it 5 and a private key's header with its body in JSON text 1, the reason 3; each month committed alone and a
# refused month unstaged 2, after a refused month's files were swept into the next month's commit; the sessions in
# a commit counted from what git staged 2.
# 5.3.3 adds 16 to both (doctor.py), after a Mac with only the Claude desktop app had nothing to install into on
# 2026-10-30: the app's own Claude Code as a known location 2, the reason in the finder's comment 2, a location
# pattern expanded with the newest version folder first 10 (the function and its docstring 2, a plain location 2,
# the version order 4, spacing 2), the glob import 1, the finder reading patterns 1. And 2 more to the plugin
# (setup.py): each harness named before its plugin install, which prints nothing for up to a minute, after a first
# install that looked hung. And 11 more (setup.py), at Rajiv's direction that day that anyone can install without
# running into problems: with no harness on the Mac, setup stops before changing anything and says which app to
# install (the message naming the harnesses asked for 6, spacing 2, the stop in main 3).
# 5.3.4 adds 70 to both (guards.py), after an unapproved site deploy and an early Homebrew tap merge on 2026-10-30:
# a shell script a command runs, read and followed three deep so a deploy inside it waits for approval 44 (the file
# reader 25, the follower 11, its limits 2, spacing 6); a push or merge to a repository listed in deploy_remotes 15
# (the remote match 5 and its spacing 2, the merge and push checks in _targets 8); the Claude desktop app's terminal
# tab guarded like Bash 8 (the shell-tool test 4, its spacing 2, the tab's own folder 2); a --dry-run publishes
# nothing 3.
# 5.3.5 adds 216 to both (commit_check.py), after four README screenshots in one commit on 2026-10-30 each needed an
# approval code for a match in their compressed pixels, and the same patterns matched 1,743 of the 8,982 images
# tracked in the principal's repositories (51 of 80 HEIC photos): PNG, JPEG, GIF, WebP, HEIC and AVIF read by their
# structure, so everything but the pixel data is scanned and compressed text is inflated. The section's comment, the
# format and scan-end patterns and the coded HEIF item types 10; the reader that follows concatenated images and
# keeps what comes after them 13; PNG chunks 20 (the zTXt, iCCP and iTXt text inflated 7); JPEG segments and each
# scan's coded data 21; GIF blocks 14, sub-blocks 5 and palettes 3; WebP 6 and its RIFF chunks, animation frames
# included, 13; HEIC and AVIF 13, their boxes 12, the item types 8 and the item locations 23; inflation within the
# 32 MiB bound 8; spacing 28. images() 12, an image's added lines replaced by the text its HEAD version did not
# carry, and its spacing 2; the key rule reading that text in scan() 2; the call in problems() 1; the zlib import 1;
# the docstring's sentence 1.
# 5.3.6 adds 26 to both (guards.py), after the Ownwords release and npm publish on 2026-10-30, run from the
# synthesis-skills checkout, counted as two deploys of synthesis-skills: a publish identified by what it publishes, the
# function 21 (its docstring 4, the release's repository 4, the npm package path 11, the folder otherwise 1, def 1),
# npm's options that take a value 1, spacing 4. And 118 more to the plugin (synthesis-daily-rituals'
# stop_reprompts.py), the weekly count of Stop-hook send-backs Rajiv asked for that night: the module's docstring and
# shebang 15, imports 8, the hook's labels 7, the archive's location 2, the hook's words read from its blocking-error
# report 5, each send-back in the window found by its file's last write 27, the count by check, harness and repeated
# item 14, the command line and its report 25, the entry point 2, spacing 13. And 48 more to the plugin
# (synthesis-onboarding), a compaction brief in every synthesis workspace's instructions at Rajiv's direction on
# 2026-10-31, for every user rather than him alone: in workspace.py, add_brief 24 (its docstring 2), with_brief 8,
# the section's comment 3, the markers 1, the glob import 1, the new workspace's seed 1, spacing 5; in setup.py, the
# --compact-brief flag 2 and its call 3.
# 5.3.7 adds 6 to the plugin (decay_sweep.py), after a second mid-day run's record was never swept: its name 1, the
# match that reads it 0, its place after the first mid-day and before the day-end 5.
# 5.3.8 adds 1 to both (reply_check.py), the Stop hook's two phrases for an external wait handed back to the
# principal (2026-11-02). And 104 more to the plugin (synthesis-daily-rituals' stray_lessons.py), day-end's check for
# lessons written into project records instead of the lessons folder, after the principal asked that day for every
# lesson in the usual place: the module's shebang and docstring 16, imports 8, the heading and label markers 2, the git
# helper 3, a line's marker test 2, the section a marker covers 13, the markers added since the date and unlinked 23,
# the command line and its report 22, the entry point 2, spacing 13.
# 5.3.9 adds 1 to both (guards.py): the docstring line saying a `--help` publishes nothing and why `-h` stays held.
# And 33 more to the plugin (synthesis-skills-manager's release.py), a GitHub release for each version at Rajiv's yes
# of 2026-11-02, since GitHub's release list still showed a 4.x release as latest: the stage's docstring line 1, the
# GitHub remote pattern 1, the CHANGELOG entry reader 4, github_release 22 (def 1, docstring 2, the tag and the
# GitHub remotes 2, no remote or a dry run 4, the loop 2, create unless it exists and refuse on failure 5, read back
# as latest 4, the line and its return 2), its call in main 1, spacing 4.
# 5.3.11 adds 13 to both (doctor.py), the hook self-test at background priority, after the Synthesis Console, a launchd
# Background job, kept showing the warning 5.3.10 meant to clear: background_priority 7 (def 1, docstring 2, the
# priority read on Linux 2 and on macOS 2), spacing 2, the self-test's docstring line 1, the time reported rather than
# judged 3.
# 5.3.12 adds 163 to the plugin. 48 in synthesis-slack-sync's thread_checker.py, after it listed a thread under a
# channel whose heading came 566 lines earlier and listed the thread's replies as parents (2026-11-03): the pattern
# for a heading naming one channel and its comment 4, the colon-less `(TS n)` stamp's comment 1, the reply-link
# pattern and its comment 2, the heading levels' comment 2, a channel id written on a line and the link targets it
# skips 2, stamps_in's reply links 3, line_channel 12 (def 1, docstring 4, the ids outside links 3, the nearest one
# before a TS 2, spacing 2), and in extract_threads the evidence rank in place of the thread list 0, the scope of
# enclosing channel headings 1, the heading block 7 (17 lines in place of 10: its level and the channels it ends, a
# heading that names one channel or writes one id, a heading carrying a TS never a section of threads read), each
# TS's channel by where it is listed 4, the best reading of a TS kept 10. And 115 in synthesis-skills-manager's
# release.py, the Homebrew formula moved to each release's tag at Rajiv's approval of 2026-11-03, after it had stayed
# at 5.0.3 through eleven releases: the docstring 3, imports 2, the canonical repository, the tap, the formula and the
# failed check states 4, archive 2, archive_sha256 12, tap_formula 7, serves 2, homebrew_formula 44, homebrew_merged
# 19, their spacing 12, the calls in main 8.
# 5.3.13 adds 27 to the plugin (synthesis-skills-manager's release.py), after the 5.3.12 release took three runs by
# hand for GitHub's 502s (Rajiv's yes, 2026-11-05): the docstring line 1, the server-error pattern and its comment 4,
# retrying 14 (def 1, docstring 3, the loop and the stage 3, a server error or the last attempt 3, the notice and the
# wait 2, spacing 2), ci_state's second read 4 (the loop 1, the check and the break 2, the wait 1),
# the tap branch gone after the merge 4 (comment 1, the call 1, its answer 1, the line when it stays 1).
# 5.3.14 adds 31 to the core and 51 to the plugin (Rajiv's yes, 2026-11-05), after an idle compaction applied a summary
# whose in-flight items were 2 h 22 min old with nothing saying so, and a tap job with no runner stopped a release: in
# hook.py 30, the docstring 1, the pause threshold and its spacing 3, _away_note 20 (def 1, docstring 4, the end and
# the time 2, the threshold 2, the span 4, the end's time 2, the note 3, spacing 2), the Stop hook recording the
# turn's end 6; in board.py the session's `ended` 1; in release.py 20, no_runner 7 (def 1, docstring 2, the check 2,
# spacing 2) and homebrew_merged 13 (docstring 1, the rerun count 1, the failing checks 1, their runs 4, a run
# running again 2, the rerun and its notice 4).
# 5.3.15 adds 59 to the core and 66 to the plugin (Rajiv's yes, 2026-11-05), after Codex ran none of synthesis's
# hooks while doctor reported them trusted: in doctor.py 59, imports 2, codex_plugin_hash 25 (def 1, docstring 4,
# the walk 18, spacing 2), codex_trust_baseline 8 (def 1, docstring 2, the key 2, the path 1, spacing 2),
# check_codex_trust 17 (signature 1, docstring 1, the fingerprint 5, the baseline 5, a stale approval 5), APPROVALS
# and report 9 (the names 1, report 4, spacing 4), main 2 fewer; in release.py 7, the docstring 1 and the doctor
# stage 6 (the checks and their report 3, the approvals waiting 3).
# The knowledge-base distribution skill adds 857 to the plugin (the core is unchanged; Rajiv's yes, 2026-11-09): its
# read-only MCP connector,
# which serves an organization's published knowledge base to people its Claude and ChatGPT workspaces cannot reach.
# server.py 224: FastMCP's Google provider with the access list at sign-in and on every token, the tool-call check,
# the OAuth store (memory, or Firestore encrypted and prefixed), search and fetch in the shapes ChatGPT expects,
# /health and the start. source.py 192: the shallow git clone with a private copy of the deploy key and strict host
# keys, the remote-head check, snapshot swap and removal, the last good copy kept on any failure, and the refresh
# thread. corpus.py 131: documents from the published references folder, never through a symbolic link, front
# matter through synthesis/yamlish.py (reused, not copied) and the provenance stamp. search.py 124: BM25F ranking,
# word folding and snippets with the standard library. config.py 112: every environment variable checked at once.
# access.py 61: the access list, verified addresses and hosted domains. The package docstring and entry point 13.
# The connector runs in its own image, so nothing in the core could be reused beyond the YAML reader.
# The same skill's build_plugin.py adds 436 more to the plugin (the core is unchanged; Rajiv's yes, 2026-11-09): the
# plugin build an organization kept as its own script, made general, every organization value now coming from its config, exclusion list and
# templates. Each count includes the two blank lines before it. The shebang and docstring 19; imports and the
# plugin-root path 18 (synthesis/yamlish.py and the connector's front-matter split, reused, not copied); constants 37
# (the default lint patterns 10, the config schema 14, the limits 2, names, versions and placeholders 11);
# check_shape 20 and load_config 49 (every config problem reported at once, then the defaults); glob_to_regex 16;
# read_excludes 8; git 7; collect 21 (exclusions, hidden paths, links never followed); one_line 4; build_index 19;
# fill 17; guard_output 13; dump 4; resolve_commit 16 (the UTC version, {count} refused on a shallow clone);
# uncommitted 8 (what is read must be the commit the stamps name); read_knowledge 30 (the lint, OKF front matter and
# the stamp); render_skill 17; manifests 22; main 82; the entry point 4. Its publish_plugin.sh is shell, outside the
# count.
# The same skill adds 335 more to the plugin (the core is unchanged; Rajiv's yes, 2026-11-11), so an organization's
# IT team manages who reads its knowledge base and a Gemini notebook can read it too. 141 for access by Google group:
# groups.py 110, the roster of each allowed group's members from the Cloud Identity Groups API (the docstring 9,
# imports 7, constants 4; google_reader 17, a GET as the service's own account with the read-only groups scope;
# GroupRoster 73: the class and its docstring 3, __init__ 9, people_in 19 following nested groups once each,
# refresh 16 keeping the last good roster for at most three intervals, current 4, contains 4, start 11 with its
# refresh thread, stop 3, health 4). server.py 11 (the roster started before serving and stopped on any failure,
# its state in /health, fetch serving the plugin's guide), access.py 10 (a group member passes; an unreadable roster
# refuses with a reason a person can act on), config.py 6 (KB_ALLOWED_GROUPS and KB_GROUP_REFRESH_SECONDS, either
# list enough), corpus.py 4 (the guide beside references/ kept apart from search). 194 for publish_drive.py, the copy
# a CI step keeps current in a Drive folder, signing in through workload identity federation so no key is stored:
# the shebang and docstring 26, imports 14, constants 4, Refused 4, call 19 (a refusal names the status, never the
# token), access_token 28 (the token given, or the step's OIDC token exchanged at Google's Security Token Service
# for a service account's), published_files 18, drive_files 19 (every page, duplicate names refused), upload 11
# (replaced in place or added), sync 29 (unchanged files left alone by MD5, dropped ones to the trash, the notebook's
# manual steps named), main 18, the entry point 4. Each count includes the two blank lines before it.
# 5.5.0 adds 453 to the core and 880 to the plugin (Rajiv's go on the plan, 2026-11-11), after three things that
# happened in one week: a deadline that could not be undone lapsed as one row among many, an agent staged a meeting
# into the same day three days running, and a repository whose rule was "pull requests only" turned out to have
# taken 61 direct pushes. Five review rounds by a second model shaped the two guards, and every finding has a test
# that failed first.
# In guards.py 400. The same-day rule 157: _invited_today 43 (the rule's setting, the principal's own addresses,
# each event of a call judged by itself, its zone, its guests, a move that names no guest list), _falls 19 (today
# as written, on this clock, in the event's zone, or not knowable), _invitees 15 (guests in whatever shape a
# connector gives them, removals and rooms left out), _own_hold 15 and HOLDS_READER 4 (the holds ledger's own
# reader says which holds are in force today), _starts 11, _events 9, _keys 8, _today 4, the start keys and their
# comment 5, the address, month and written-date patterns 3, the guest and calendar-write patterns and the address
# keys 5, check_send's approval of its own 11, _sends 2 (a quiet move to today is not quiet), spacing 2, an import 1.
# The shell reader 16: _simple 5, _commands 7 and _parse 4 report the `&&` chain each command stands in, so a
# branch switch counts only for a push that runs only if the switch succeeded.
# The pull-request gate 227: _gated_push 68 (where a push can go, every branch at once, routing config, the default
# branch or the lack of a record of it, what earlier commands left current, each refspec's destination),
# check_pr_gate 58 (the line's pushes, what rerouted a push or moved the branch before it, the approval for one
# exact push), _push_options 32 (options as git reads them), _push 28 (a push through aliases and leading options),
# _switched_to 13, _repo_names and the section's comment 6, the git commands that are never aliases 4, the push
# options 5 and their short forms 2, the routing prefixes 3, the two refusal phrases 4, the rebase options that
# take a value 1, spacing 2, the dispatch line 1.
# In doctor.py 50: check_pr_gate 46 (commits on a gated default branch that came through no pull request, a
# checkout that records no default branch, a repository with no checkout here), its call 2, spacing 2. In
# install.py 2: the chief of staff's scripts in the runtime 1, the docstring's line on hook approvals 1. In
# sends.py 1: a moved event is a calendar write.
# And 427 more to the plugin. slot_check.py 224, the verdict that goes with every proposed meeting time: judge 108
# (the same day, protected hours, working hours, the deep-work block, the meeting load, placement beside existing
# meetings, an existing touchpoint with the same people, the requester's deadline), main 31, the docstring 19,
# moment 13, free_blocks 12, imports 10, the entry point and its spacing 10, part 5, stop 4, hm 4, clock 4, the
# verdict order 2, the beside window 1, the address pattern 1. decay_sweep.py 143, critical deadlines reported
# apart from the rest: critical_row 26, collect 20, alert_today 17 (three days out, one day out, the day, past
# due, moved off a day the workspace does not work), main 17, critical_lines 15, alert 15, declared 9, the
# docstring 6, parse_plan 6, imports 4, the path to the core and the lead and alert days 7, the keyword net 1.
# ritual_state.py 43, a ritual record refused over a past-due critical deadline: critical_deadlines 27, the
# docstring 5, today 4, cmd_record 3, the sweep's import and its spacing 3, the clean outcomes 1.
# build_packet.py 4: a row tagged critical is refused. sync_watermark.py 13, after two workers advancing one
# store at once lost 27 of 632 advances (reported 2026-11-11): held 12 (the store read, changed and written back
# under a lock), its imports 2, spacing 2, and one line fewer in each of begin, advance and defer.
# 5.6.0 adds 284 to the plugin, 49 of them in the core (Rajiv's go on the plan, 2026-11-11). linkedin_messages.py 216,
# LinkedIn's two inboxes as a ritual surface, after a principal found messages there that no ritual had shown him:
# main 40 (the two commands, the day a plan counts from, the inbox's name, an empty inbox, a conversation open
# during the read named), parse 40 (each conversation from the list's text, a sign-in or security page above the
# list, an inbox the reader says is empty, the coverage, the opened count and the line with its inbox), entry 32
# (who, when shown twice or once, who spoke last, unread counts, LinkedIn's own reply nudge, InMail, the account on
# either side of the closing sentence), the docstring 27, plan 27 (the declaration, each inbox's address in the
# new-message view and the day it is scrolled back to, an inbox with no address refused), when 17 (a clock time
# for today, a day before it, a date from last year), imports 8, stop 5, the path to the core and no bytecode 4,
# the entry point 4, the list's patterns 12 (the closing sentence 2; the clock, the day, the months, the unread
# count, the nudge, the status line, the wall, the view's address, each inbox's address and a first read's reach
# 1 each). sync_watermark.py 3: `linkedin` among
# the stores that move only with their reader's coverage 2, the docstring's line 1. decay_sweep.py 16, after nine
# drafts and a ledger carried deadlines the sweep never read: collect 12 (a declared folder of other records, each
# file read as of the date in its name or of today, a plan outranking a record), main 2 (the flag and its roots),
# the record-name pattern 1, declared 1. In the core, approvals.py 43 and hook.py 6, after a principal typed nine
# codes after one "approve" and eight were passed over without a word (2026-11-11), and after a second model's two
# reviews of the reader: typed_text 19 (what a harness wraps into a prompt, from a name's first opening tag to its
# last closing tag, taken out in one pass over the tags where the old pattern took seconds on a long prompt, a mark
# where each block was so no list runs across it), the patterns 10 (the list after the word, with a negation before
# it as part of the match, and its comment 5; one code's shape, a space inside a line, the negation, the mark 1
# each; a tag and its comment 2; less the old block pattern), mentioned 6 (every code-shaped word in the message),
# _prompt 4 (each block of a record read by itself, one marked as not the principal's left out), typed_codes 3,
# the module docstring 1; in hook.py, user_prompt_submit 6 (a pending code that is in the message and was not
# approved is said aloud).
# 5.7.0 adds 735 to the plugin, 322 of them in the core (the request came from the principal through his operations
# seat on 2026-11-11, with two additions the same afternoon; he gave the release its go that day). travel_check.py
# 285, after an evening 28 miles from a principal's home sat on his calendar for six days with no travel time, route
# or fare: judge 112 (each in-person event of the days asked for: an exact address, the event's travel line, a block
# on each side with every line a traveler needs, whose a block is, an arrival early enough, and the four cases only
# the principal settles), main 34, the docstring 23, place 19 (no place, the principal's base, anywhere else; a
# street address is a place whatever else the location says), days 15 (the days an entry covers, so one under way
# counts), the entry point 13 (a read it cannot make sense of exits 2), exact 11 and street 6 (what an address is:
# a venue's number, a room and a time of day are not one), lines 10 (a block's labeled lines, read through HTML, a
# placeholder counting as none), form 6 (a travel line is one of its three forms), tidy 5, stop 4, imports 11, the
# patterns, constants and the path to the slot check 16. slot_check.py 45: judge 25 (the trip there and back as
# taken time, an in-person slot refused without its minutes, when the principal is home, and what the night
# leaves), morning_after 9 and span 5 (the next morning's first commitment, shared with the travel check), the
# docstring 3, main 3. ritual_state.py 82: travel 33 (where a workspace checks travel, no record without today's
# result, with one that does not agree with itself, or while an event lacks its travel), choices 28 (no record
# while the plan puts a choice with no recommendation, or with no word on its cost where it commits the principal's
# time: a bare accept-or-decline had got a yes), the docstring 7, the seven patterns 9, cmd_record 3, an import 1,
# main 1. build_packet.py 1 (validate: every row that is not blind recommends). In the core, guards.py 314 and
# paths.py 8, after two review rounds by a second model and seven replays of 30 days of recorded commands:
# check_travel 35 and _place 8 (a calendar write at a place carries its travel line in one of its three forms; what
# a place is comes from the chief of staff's own check and the principal's policy; a place is read under any of its
# field names), _self_grant 60 less the 18 it took over from check_self_grant (each reading of a command judged:
# every write looked at whether or not a protected folder is spelled out, a link made and written through at once,
# a path handed to a program not known to only read it, a script judged by its own code and by what reaches it,
# and only a readable command where no session has reason to stand), _landing 38 (where a utility lands what it
# writes: -t, both ends of a move, dd, install -d, compressors, sort -o, uniq, an awk program, find, sed and perl
# without their script, a reference file only read), _python_writes 30 with OS_WRITES 2 and OPENERS 3 (a Python
# program read by its syntax, since a pattern stopped at the first closing parenthesis: whether it writes into a
# protected path, whether it writes at all, and a path spelled through a name, a join or an f-string), _resolved
# 28 and _put 16 (every reading of a command with its variables put where they are used: assignments, +=, a loop's
# list, the environment, a default, a trimmed end), _ran 19 (the script an interpreter runs is its first operand
# past its own options, so a program handed the hook's file is not running it), _awk_writes 13 with its token
# pattern and names 2 (an awk program's redirect, pipe or system call; a printed bar and a comparison are none),
# _named 11 and _changes 11 (the paths a command hands an unknown program, and whether a command find runs changes
# its files), READERS with its reason 9, _memory 8 and _material 8 (a project's memory notes and a saved tool
# result are the agent's own), _bare 5 and _commands 2 (the files xargs hands a command are marked, and env -C runs
# its command in the folder it names), SCRIPTED_WRITE 2 (node's fs methods and perl's open), the thirteen patterns
# and constants 13 (the Drive publisher among the deploy patterns), imports 2, spacing 4, check_destructive 1,
# _shell_writes 1 and check 1 (the destructive guard and the claim check read the same readings); in paths.py,
# spelled 4, inside 3 and an import 1 (a path compared as a Mac's file system finds it).
# After a third review round, three more replays and probes of its own, guards.py 263 more: _python_writes 182 with
# six constants 6 (an inline Python program read alone and by its syntax: a call known by the module it comes from
# however it was imported or renamed, arguments by keyword, a target the program spells judged where it leads, a name
# followed through assignments, loops, `with`, defaults, the program's own functions, lists and attributes, the words
# after the program and the variables of the environment placed where it reads them, what a file holds kept apart
# from where it is, a link judged at both ends, a helper's one caller, a folder the program changes into; 30 days of
# recorded commands held 23 such programs refused for writes they never made), _program 23 less the 11 it took over
# from _ran and the 4 from _python_source (how Python is handed a program: -Bc, -cPROGRAM, an option that takes a
# value), _awk_writes 20 and _string_writes 8 (a division is not a pattern, a comparison in parentheses is no
# redirect, a command given as one plain string is read as a command), _self_grant 13 (each command with its own
# stdin, the variables the command sets, a relative link read from its own folder), _commands 11 and _parse 2 (each
# command's own stdin; cd -, pushd and popd), _own 9 less the 6 of _memory it replaces (a session's saved workflow
# scripts are the agent's own), check_travel 6 (the policy read only for a call that names a place; a title that
# starts with the block word itself), _bare 2 (env --chdir= and sudo -D), spacing 2. slot_check.py 18: hour 8 (a
# policy hour that is no time of day stops the check), morning_after 4 and first_thing 3 (the morning begins at the
# policy's hour, entry or none), judge 1, spacing 2. ritual_state.py 27: _items 23 (a plan's choices under a heading
# of their own or as entries of a list, fenced blocks left out first), two patterns 2, travel 1 and choices 1 (an
# event's start is a whole date and time).
# After a fourth review round, guards.py 44 more: _python_writes 26 (the path an open call opens and the name of the
# file it hands back, a loop's rows as each name's values, a helper's default and its call of itself, a folder change
# under another name, a copy that keeps links, fileinput told to edit, os.open only reading, a file given as
# filename=), _commands 5 (a wrapper inside a wrapper; the folder stack turned by number), _self_grant 7 (a copy onto
# a note or a script lands on it, not inside it; a link made and then moved is that link at its new place), VALUED 2
# and _landing 2 (a mode, an owner, a size or a date is not a file), _awk_writes 1 and _string_writes 1 (a file name
# in two strings cannot be read; a command given whole keeps its folder and its unknown programs). slot_check.py 12:
# morning_after 8 and first_thing 5 less 1 in judge (a return after the morning has begun leaves no night).
# travel_check.py 1 less (the night is said by the slot check). ritual_state.py 10: _items 6 (the list's next entry
# begins another choice), _day 3 and travel 1 (each event's start and end is a whole date and time within the
# result's days).
# After a fifth review round, which found the fourth's fixes holding and ten refusals of ordinary work, guards.py 26
# more: _python_writes 24 (a command the program spells whole is judged as the shell guard judges a command, a file
# it found standing in for one word of it, reading flags are read however they are spelled, a name built with % or
# format keeps its folder, the last part of a path names no folder, a helper's keyword-only parameters are bound, an
# archive's member is unpacked where the call says, two files already open are judged where each is opened) and
# _self_grant 2 (a copy into a memory folder is judged by the note it makes there). ritual_state.py 1: a pattern (a
# recommendation on a choice's title line counts).
# After a sixth review round, which found two ways through the rule the fifth had added and two refusals of ordinary
# work, guards.py 22 more: _python_writes 18 (a command a program starts is judged in each folder the program may
# have changed into, with the program's configuration, the variables it sets, a list handed to the shell and a script
# fed on its input; a reading flag is known by its name in os; a name that walks a list of plain values is one of
# them), _landing 2 (the folders find searches are its operands before the expression: a pattern or a type letter is
# no file) and _self_grant 2 (a program that starts a refused command is told which rule refused it).
# After a seventh review round, which found four ways through what a command a program starts is given, one choice read
# as an example and one refusal of ordinary work, and after the same question was then put to the shell guard and to a
# folder that holds a protected one, guards.py 191 more. _python_writes 123: the folder each call is made in, followed
# in the order the program's statements run and a function's too, a descriptor standing for the folder it was opened
# on, 38; the variables a program keeps for a command however the mapping is kept, and a script written down a pipe,
# 39; a started command judged as the program it really runs, with the words after a shell's script, asyncio's and
# pty's ways to start one, and from the part of a folder that can be read, 13; a target judged from each folder the
# call may be made in, 11; what a walk or a pattern finds under a folder that holds a protected one, 13; a file named
# beside a descriptor and a tree removed, moved or copied over whole, 5; sys.executable, a walk's folder apart from its
# names and what a helper's one caller hands it, 4. _placed 21 with POSITIONAL, REBOUND, _shell_input 2 and _program 1
# (the words after a shell's script are put where the script uses them; sh -s reads its script on stdin). _reaches 10,
# _self_grant 5, _landing 3, _protected_roots 2 and WHOLE (a target outside a protected folder that changes it: a
# folder changed throughout that holds it, a pattern that reaches in). _find 7, _commands 3 and _changes 3 (each
# command find runs is a command of its own, a shell it runs read by its script). _string_writes 4 and _named 1 (a word
# handed to a program the guard does not know is read as a command line). WALKS, STARTS and PLACED, one line each.
# ritual_state.py 18: _shown 15, _items 2 and ENTRY (an example is what Markdown shows as code, so options indented
# under a list entry are read). slot_check.py 27: judge 20, clock 5 and the docstring 2 (the meeting load counts only
# events someone else is on; protected windows stand beside prose; 24:00 ends a day).
# travel_check.py 10: judge 8, BESIDE and TRIP (an entry beside an event that is titled like a trip is named as its
# travel in another form, not reported as no block).
# After an eighth review round, which found twelve more of the same kinds (a command another command runs, a value a
# program keeps before it moves, a pipe, a variable, an example read as a choice, a time that cannot be judged), and
# after the guard's own probes of a folder it cannot read, guards.py 103 more. _python_writes 39: a relative path made
# whole (abspath, realpath, resolve, absolute, getcwd, cwd) judged from where the program stood at that call, in a
# target and in a started command, 11; a pipe judged with the process it belongs to, by the name the process is kept
# under, and what is written down it piece after piece read as one script, 10; the names' fixed point as a function,
# run again once the folders the program may stand in are known, 9; with_suffix, with_name and with_stem spelled, 4; a
# walk or a pattern from a relative folder, glob's root_dir and a folder reached through a link, 2; a protected path
# kept in any mapping beside a variable the started command leaves to its environment, 2; a tree removed or moved away
# apart from one copied over, 1. _commands 21, Quoted 6, MESSAGE 3, STARTERS 2 and PROMPTED 1 (a word handed to a
# program the guard does not know is read as a command line only where it starts as a command, the value of a message
# option is words for a reader, and a command read that way is judged for what it writes, runs and starts; find's
# -execdir runs in the folder of what it found). _led 17 (a cd into the folder of a spelled path, a fresh temporary
# folder or the folder it is in is followed; any other substitution is a folder the guard cannot read). _self_grant 7
# (a relative write in a folder the guard cannot read, in a command that names a protected folder; the approved
# lines' folder removed or moved away whole). _placed 5 (quoting starts over inside a substitution). _find 5 (-execdir,
# -okdir and BSD's -f). _landing 2 and VALUED 1 (xxd's second operand is its output), GONE and OVER in place of WHOLE 1,
# less 4 in _string_writes, 2 in _deploys (the publisher is found past the interpreter's options by _program) and 1 in
# _named. slot_check.py 4: judge (a personal marker is a tag matched as a whole word; a plain word stops the check).
# travel_check.py 2: judge (an event at a place with no start it can read stops the check and is named).
# ritual_state.py 7: _when 3, _day 1, travel 1, QUOTE and _shown 2 (a quoted example is an example; an event that ends
# before it starts is refused).
# Before the ninth review round, after 254 plain commands and programs of this project's own were put to the eighth
# round's answer, guards.py 84 more. _python_writes 41: what names no folder (a path taken relative to a folder that
# holds it, one part of a path, a path flattened into a name, a digest, a length), and that relative path itself when
# both ends are spelled, 26; a word of a list built round a path the program found keeps that path, and a script it
# cannot read is refused, 5; a fresh temporary folder is a folder somewhere else, also when `with` names it, 4; what
# is written to os.popen is the command's input, 3; the standard library's own writers (a log file, a download, a
# temporary file made in a folder it is told), 3. _own_text 16 (a keyword argument or a statement of a program handed
# to another interpreter is not a variable the command sets). _commands 8 ($PWD and $OLDPWD are the folder each
# command is in and the one before, in its own words and targets and not in a script it hands a shell; what printf
# prints into a shell is its format with its words put in). _self_grant 6 (a command find -execdir runs is judged at
# the top of the search and in each protected folder under it). _led 5 (any word that starts with a substitution the
# guard can read: a temporary file, the top of the repository). _put 2, PLACE and DEEP (the folder a command is in).
# LIBRARY_WRITES 2. OPAQUE and _named 2 (a program for an interpreter the guard cannot read is held for each path it
# names).
# After a ninth review round (eleven findings at the edges of the eighth round's answer) and the probes that followed,
# guards.py 56 more. _python_writes 47: the folder a call is made in is followed through a `with`, a `try`, a branch,
# a loop and the program's main block, each in the order its statements run (a branch may not be taken, a loop may
# run no times or leave at any point, a handler and a finally may start from any point of the try, the body of
# `with contextlib.chdir` runs in that folder, and a change passed over by `suppress` may not have happened), 34; a
# descriptor stands for its folder as it stood when it was opened, 5; a process kept under a second name is the same
# process, 5; the parent of a path and `dirname`, 3. _commands 2, WORDS 2 and _named 1 (a handed command line starts
# as a command with any program the guard has a rule for, a reader included since it may redirect, and not with a
# shell's own word or a word a sentence starts with; a message attached to its option, `--body=...`, is words for a
# reader). _landing 2 (an operand that is `-` is the input, so the operand after it is still the output). _bare 2
# (what `trap` keeps to run when the shell ends). travel_check.py 11: is_block 10 and STEP (a travel block is known
# by the form of its title or by its lines, so an event whose title only begins with the block's word is an event).
# ritual_state.py 2: FENCE (a fence left open and an HTML comment are not the plan's own text).
# After a tenth review round (twelve findings) and this project's own probes of its answer (452 commands and
# programs and 36 plan shapes), guards.py 394 more. The probes showed one cause behind the needless refusals each
# round had met a case or two of: a name was read only when it was given one value, once, in one place (30 of the
# first hundred everyday programs run from inside a transcript folder were refused for it, 19 of the second).
# _python_writes 382. A program is read through every value a name may hold: its body 123 (what the program gives
# each name, each field of its own object and each entry of its own table: its assignments, a class's constants and
# fields, a data class's and a named tuple's, a parser's defaults, setattr; which functions' callers are all seen
# (not wrapped, not given another value, map) and what each hands back; the rule for a call named as a writer),
# gather 24 (what each function is handed, what each loop visits, each name where it is read), elements 25 and
# columns 18 (what a loop visits: a list, its rows, zip, enumerate, a table's values, what a walk or a pattern
# finds), spellings 18, values_of 14 and outer 5 (a target read once for each value; one of two values), key_of 11,
# entry_of 10 and table 14 (a field, an entry by its key or by a key held in a name, a place in a list, the
# environment with its default), spelled 20 (those readings, a template filled, a list joined, Path.home()),
# given_to 3. Each function by its own names: scope 16 and nodes_of 7. Each name where it is read, in the order the
# program runs: gives 16 (what an assignment gives, a pair unpacked, mkstemp's) and order 7. A call of the
# program's own function read by what that call hands it: answers 15, hands 10 (taken out of settle, kept between
# settlings) and asked 5 (a method is told from a function of the same name; a class reaches its __init__).
# folders 7 (a descriptor opened beside another), descriptor 4 (a number, and what os.open or mkstemp hands back,
# is no path), home 3 (the home a command or a program gives itself), elsewhere 3 and inward 2 (what a walk found
# from where the program stands only goes further into a folder named before it), named 3 (that, and the
# environment the program sets), settle 1, less 2 in leads. BY_NAME 4 and PATH_KEYS 2 (a call named as a writer in
# any library is judged where its path lands). check_self_grant 3 (a command that gives HOME its own value).
# _bare 1 (`trap --`), _own_text 1 (a program handed in double quotes), _named 1 (a message value given apart from
# its option).
# slot_check.py 22: morning_day 9 (a morning's outing is judged against the next night), judge 9 (an event is taken
# time on each day it covers; a slot on top of another event says so), morning_after 3 and first_thing 1 (a
# commitment begun before the return leaves no night). travel_check.py 2: judge (a block-titled entry with no clock
# times is an event; the outing's own way there and back is no commitment of the next morning).
# ritual_state.py 23: _items 12 (the entry an explanation stands in; a deeper heading or a bold line is a title),
# choices 3 (a closing line closes when it says what was decided; a recommendation marked on the option), ITEM 2,
# OPTION 2, FENCE 2, OPEN 1 and HEAD 1 (a quote inside a list entry, a heading or a row of a table as an option, a
# sentence that begins with the word, a fence longer than the one it holds).
# The eleventh review round, and the probes and the replay after it, add 389 to the plugin, 345 of them in
# guards.py (the bar the principal set on 2026-11-11: a round with no ordinary way through and no ordinary work
# refused). The round's eight findings in the Python reader were one gap, a field or a key read as one set of
# values whatever carried it, so a member is now read by the thing that holds it. In _python_writes: its own body
# 100 (a table or a row spelled out once and only read, handed as `f(**table)` or `f(*row)`, written out; each
# class's lineage, the __init__ that builds it, its kin and the function each node is written in; an argument
# parser's defaults; a class that keeps its keywords as its fields; the census of what each thing is given after
# it is made; where a writer by its name takes its path), part 42 (what one member of one thing holds: a table's
# entry, a list's place, an object's field, the environment's variable, and what it was given since, the last
# plain gift along one path standing for those before it; a thing that holds itself read once), resolve 10 and
# follow 30 (each thing an expression may be, as the place that makes it; a finished reading kept, one that runs
# away cut short, after the replay met two recorded commands that did not come back), built 27 (what an object's
# field holds as it is made: what the __init__ that runs gives it from what that call hands it, a base's through
# super().__init__, a field handed by place or by name, the class's constants and properties), under 19 (a value
# read with what one call hands the function and the object it is called on; a name the function gives another
# value is either, which a function that rebinds what it is handed had slipped past since the tenth round),
# sel_of 17 and path_of 6 (a member read or store, and the path it is reached by), named 15 (a member is built
# from what it holds, the program's own function from what it hands back, a comprehension from what it makes
# each one of; one member followed once), order 14 and flat 2 (the last plain gift before each read; a main block
# in line), members 11 (with its default; kept between settlings), asked 10 (`cls(...)`, `super().__init__(...)`,
# a method by the class of what it is called on, and a call on a file or a string is no call of the program's own
# method), stringy 9 (what reads as a path and not as an object or an open file), selves 7, read_as 7, is_member
# 6, spelled 5, key_at 5, handed_field 4, settle 4, gifts 3, keep 3, one 2, lineage 2, gives 2 (a pair unpacked
# from anything is its first and its second), elements 2, builds 2, outer 2, held 1; less table 14, answers 8,
# entry_of 8, key_of 4 and gather 2, which the member model replaces. BY_NAME 4, STRINGS 3, FOREIGN 2,
# OBJECT_FIRST 1, PATH_FIRST 1 and OPENED 1 (a writer in another library takes its path first, second or either;
# a library's own way to open a file).
# slot_check.py 27: judge 16 and whole_days 11 (an all-day block the principal marked, or one that says it is busy,
# takes its day; a night before an all-day commitment is not called enough; of several events at a slot's own
# hours one is the slot). travel_check.py 5: judge (the same night, said in the event's own lacks).
# ritual_state.py 12: _items 9 (a heading or a bold title after a choice's options begins another; a sentence
# between a title and its options), OPEN 2 (a recommendation or a decision that only puts the answer off), LED 1
# (a line led by a pictograph).
# The twelfth review round adds 56, 52 of them in guards.py (the principal's ruling of 2026-11-12: fix its twelve
# findings with tests first, show nothing got worse, and release). In _python_writes: census 37, less 13 from the
# body and 3 from keep, which it takes in (what each thing is given is gathered until it settles: rows added to a
# list and then copied into a table were missed in one pass), inlined 12 (what a function hands back, written with
# what this call hands it, so a factory called twice makes two objects), rowed 9 (a table filled from rows keeps
# each row's key with its value), part 4 (a table made from pairs or from another table; the round's one write
# let through), follow 3 (a union of two tables), spelled 2 (a template kept in a name), built 1 (a default made
# by a function written in place). slot_check.py 1 and travel_check.py 2 (an all-day hold; a trip into a day
# blocked whole; an all-day commitment at the principal's own place), decay_sweep.py 1 (a fence on a list mark's
# line).
# 5.8.0 adds 886 to the core and 1,070 to the plugin.
# wait.py 253, new (waiting for an expected event is a task): main 59, its usage 29, attempt 23 (a try in a session
# of its own, stopped with all it started; a program that cannot be started refuses), _watch 18, live 14, wake 11,
# _signal 10, _stop 10, _alive 8, span 7, record 7, sent_by 6, watching 6, said 3, unread 3, _folder 2, four
# constants, and the lines between them.
# reply_check.py 259 (the turn-end check reads a wait): the forms a wait takes 66 (WAITS and the patterns it is
# built from); the principal's own move 68 (THEIRS, YOURS, _theirs and their parts; a staged message, an approval
# code and a request hand them the turn); what announces nothing 43 (a wait as its sentence's subject, a label, a
# heading, a rule); held_by_harness 43 with its constants (background work the harness holds, read from the
# transcript's tail: of 815 recorded replies read as a wait, 586 were of this kind); unarmed_wait 22, check 8,
# quoted text 5, _probe 2, the module's note 2.
# guards.py 214: _unread_files 82 with _standard_base64 10, _sha256 12, HASH_SECONDS 3, check_upload 7 and the
# constants that say which tools read a local file and which names mark secrets 19 (a send's attachments are read
# as the connector reads them, before the approval, and the approval binds their bytes); temporary_addresses 20
# with TUNNELS 5, HOSTNAME, LOCAL and their parts 6, and message_problems 12 (an address that can change is refused
# before any approval); check_tunnel 13, _tunnels 13 and their two constants (a quick tunnel's start waits for a
# code); check_send 4, _python_writes 3 (a parsed program's own warnings are not the hook's to print),
# _protected 2, check 1.
# doctor.py 90: check_outbox 41, started_with 13 and connector_files 10 (the outbox is there, and the running
# connector was started to read it); check_temporary_addresses 10; check_wait_check 8; run_checks 3,
# check_shell_name 2, RELEASE_MANIFEST 2, check_codex_board 1.
# cli.py 22 (cmd_msg 10: what will deliver a message; cmd_who 6: a waiting seat; parser 3, main 3), board.py 22
# (waiting 6, Session 5, _describe 5, _held 4, _read_marker 2, ClaimConflict 1, less inbox 1), approvals.py 13
# (backed 11: a grant of a thing, held and not spent; 2 beside it), paths.py 6 (outbox 4, BOARD_FILES 2), hook.py 4
# (the mail hint at a session's start), project.py 3 (resume names a waiting seat).
# Outside the core 184: relied_on.py 94, new (main 48, its note 29, answer 17: the health of what other people rely
# on, each check put to the guard first); the knowledge-base connector 54 (config.py 40: load 18, temporary 10,
# TEMPORARY_HOSTS 6 and 6 beside them; server.py 10; access.py 4: the operator-only test mode); provenance_scan.py
# 33 (scan 9, main 9, its note 8, records 7: the folders a workspace keeps its plan in); setup.py 2 and
# autopilot_cli.py 1.
# 5.8.0, review round 3 (2026-11-12): core 342, plugin 431. A second model's 42 findings in the pieces above, and what
# the fixes' own probes found beside them, each with a failing test first.
# guards.py 201: _unread_files 65 (a url the connector reads from its own disk, does not fetch, or fetches nothing
# from for its host; an entry it would skip or rename; a source that cannot be parsed; a link of another name),
# _sha256 21 (the read runs in a thread the guard stops waiting for at its limit), CONTROL, CONTENT_ID and
# check_upload 3; _only_here 29, _carried 15, _here 7, temporary_addresses 7 and LOCAL, FILED, NAMED, _HOST, NEAR and
# TUNNELS 8 less _NAME and _NET 2 (a host is read whole: IPv6 literals, any scheme, a file's name with its line, a
# range, a wildcard-DNS name, a service's own host with a port); _tunnels 23, _reverse_host 17, check_tunnel 2 and
# NGROK, CLOUDFLARED, CARRIERS, LOOPHOLE and SSH_VALUED 7 less RUNNERS 1 (the launch forms that started unheld, and
# a named tunnel that was held).
# reply_check.py 89: held_by_harness 9 (only the harness's own entries start and end work; nothing raises); _asked 9
# with OTHERS 3 and _PLAIN 4 (a request is one put to the principal); _offered 6 with SPENT 3, USED 2 and _CODE 1 (a
# spent code offers nothing); _GETS 8 and _EVENT 1 (the session's own next step is no event); WOKEN 7 and _SEAT 4
# (the stated wake limitation passes); unarmed_wait 7, RULE 4, COUNTED 4, TABLED 3, STAGED 3 and SENT 2 (a
# first-person wait is read in a heading, a table and before a colon; a block is set aside); _NAMED 4 and WAITS 1
# (standing by for a named thing); HANDED 3 (the next clause hands the thing over); _ONCE 1, the module's note 1,
# less THEIRS 1.
# doctor.py 24: _procargs 15 and started_with 9 (the connector's environment read from the process record, whole).
# project.py 9 (_peers 13 and _recent_conversation 2, less resume 6: resume names a waiting seat when already
# bound); paths.py 9 (config 7, Unreadable 2) and cli.py 8 (main 5, _main 3): a config that is no object is
# unreadable, and a command that reads one says so in one line; wait.py 2 (attempt: a folder found on PATH).
# Outside the core 89: the knowledge-base connector 79 (config.py 65: load 22, _beyond_origin 15, _ip 11,
# old_spelling 8, temporary 2 and 7 lines of constants and notes; server.py 14: a refresh refused in the test mode;
# together its owner's five rulings and the review's three findings); relied_on.py 10 (a checker or a check that
# cannot run says so).
# 5.8.1 (2026-11-13): core 34, plugin 61. install.py: _compile 18, _compiled 12 and install 4 (the runtime is compiled
# once at install, so a hook does not compile the guards from source on every call: 72 ms to 33 ms for a shell command's
# check; and, from the release's review, a session start compiles a runtime that an older release's installer switched
# to, a compiled file is held to its source's hash and not its date, and compiling cannot fail an install).
# conftest.py at the root 27, new: under an interpreter that keeps compiled code in one folder of the person's own
# (Apple's Python), a test run keeps its compiled code in a temporary folder, in this process and in each it starts.
# 5.8.2 (2026-11-13): core 3, plugin 294. doctor.py: _reap 3 (the doctor closes the three pipes it opened to a harness
# CLI when it stops it; they were left to the collector, which Python 3.13 reports at every such query).
# build_directory_package.py 291, new (the package of method skills for a plugin directory that lists no plugin with
# hooks; it left 5.8.0 for a passage since moved): verify 48 (the nine things that fail a built ZIP), its header,
# imports and constants' notes 47, main 45 (build, --check, --changed-since), carried 23 (what a package carries,
# read from the last commit itself for a ZIP that is written), CLAIMS 20, ACTS 6, COMMANDS 2 and BY 1 (the phrases of
# a text that claims a guard, a hook or an approval code at work, sends its reader to the board or needs the
# runtime), build 17, claimed 16 (a file read a paragraph at a time, so a claim that wrapping splits is caught),
# read_list 8, depends_on 7, git 7, read_json 7, committed 7, differing 7, claims 5, Unreadable 4, is_test 4,
# count 4, and 6 lines of constants (REPO, LIST, IMAGES, ICONS, MANIFEST).
# 5.9.0 (2026-11-13): core 444, plugin 583. What the principal typed reaches a record, and the archive is copied on
# a schedule. sessions.py 288: _Session 46 (held and flush: a line torn by a cut write is finished as a whole record,
# and a copy cut before its state was saved repeats none), uncited 43 (the prompts no record cites: which files are
# read, what is passed over, and what stops the listing with its name) and _text 11 (a string that carries an escape
# is read as the text it holds), worded 7 (a prompt's first words for the listing's line, every number set apart
# from its `#`) and named 5 (the sessions a citation's id names), _export 36 and lost 35 (the stamp every export
# leaves: what it could not copy, what is gone, the schedule's own mark; a loss only the principal clears), behind 20
# (the listing stops while a transcript that may hold the day's prompts is not copied), prompts 19, natives 17 (a
# folder or a transcript the search cannot look at is named), short 13, _codex 9 (a turn is read by how it says it
# began, and a mirrored copy is one prompt), CITED 6, STRING 3 and RECORDS 1, _rebuild 4, _shift 4, catalog 2,
# find 2, _prompt 1 and 4 lines of imports. cli.py 74: cmd_sessions 56 (the prompts action, which names a prompt by
# what opens it and says where it looked; --lost; the export's exit status; `show` begins each line with its
# session), parser 10 and _main 6 (a name a command may leave out is read after an option too: `show --json <id>`
# was refused), imports 2. doctor.py 46: check_sessions_export 41, run_checks 3, check_board 2. install.py 35:
# scheduled 24 and runs_only 9 (what the loaded schedule runs, read from its own command line), _git_global 2.
# project.py 1 (_recent_conversation).
# Outside the core 139: ritual_state.py 87 (prompts 66 and _is_day 8, each with the two blank lines after it: the
# day-end record runs the listing itself and refuses a clean close over an open prompt, a folder written from no
# fixed place is refused, and a day is one written YYYY-MM-DD; cmd_record 4; 9 lines of the module's note and
# imports) and setup.py 52 (register_sessions_export 27, unregister_sessions_export 11, main 5, _homes 4,
# _export_plist 4, EXPORT_LABEL 3, workspace_archive 2, HOMES 1 and a note 1, less 6 in _points_at).
# 5.10.0 (2026-11-13): core 200, plugin 455. commit_check.py 152, the check on an entry's own time, off unless the
# config has `record_times`: record_times 57 (which lines of a staged diff are an entry's stamp, and the two
# refusals), _stamped 34 (a stamp placed by its own day in its own zone, and whether a span had begun), AHEAD with
# the note of what was measured 14, _around 14 (for each line of a file, its code fence and the dated heading above
# it, in one pass), problems 8 (a commit that brings older lines is not judged: a merge, a squash merge, a
# cherry-pick, a stopped rebase), 6 lines of imports (zoneinfo where there is one), and the patterns 19 (_SPAN 5 and
# _DONE 5, the zones and the words each a closed list after a second review, _DAY 2, STAMPS 2, and one each for
# _MARKS, _CLOCK, ENTRY, BOX and REGIONS). doctor.py 48: check_teardown 46 (it reads a list that is only appended
# to, whatever else the file holds) and the two blank lines after it.
# Outside the core 255: teardown.py 114, new (a test's teardown list: main 52, its header and imports 30, read 17,
# said 6, plain 5, listed 4), 140 for the shape in which 27 scripts import the runtime (five lines each, ten in
# autopilot_cli.py, which imports it twice): one line that says the runtime is not there, where a traceback was;
# and 1 in the knowledge-base connector's server.py, whose start line in the test mode asks for the teardown list.
# 5.11.0 (2026-11-13): core 279, plugin 279. guards.py 126: 125 for the rule that a message naming a clock time goes on a
# fresh calendar read, off unless the config has `fresh_calendar`: _time_without_calendar 33 (the setting, the times
# in the words, the age of the read, the hold's words for this harness and for one whose record is not read),
# _calendar_read 29 (the calls, then the results that name one of them, each line looked at once), check_send 14 and
# check_outgoing 15 (asked before any code and again at the approved call, a code of its own, and either code
# spending the other), to_a_person 11 (what a message to a person is, for this rule and the next), CLOCK with the
# note of what was measured 10, _reads_calendar 9, one each for CALENDAR_READ and CALENDARS, and two blank lines;
# and 1 in check, which drops the record's kept lines, so that each call reads the record anew (a rewrite in place
# can keep a file's size and its time stamp, and a Linux run then judged the lines kept from the call before).
# reply_check.py 125, the question after a message to a person, off unless the config has `reply_watch`:
# unwatched_sends 47, _result 26 (whether a call went, by its error mark and by the guard's own words for a hold,
# and when), 14 for the turn's reader now shared with the calendar read-back (_turn 21, unread_calendar_writes 7
# fewer), _stated 21 (the statement's line on the board), check 11, HELD 3, TIMERS 1 and two imports. wait.py 17: the
# statement that no answer is awaited (main 14, its usage line, its sentence and one import). approvals.py 11: void
# 9 (a grant and a waiting request of one subject dropped unused) and two blank lines.
# 5.12.0 (2026-11-13): core 421, plugin 421. commit_check.py 119. Of them 111 are a status table held to its own header, off unless
# the config has `status_evidence`: status_evidence 46 (a row against its table's Status column, its columns for
# evidence and its softer ones, the refusal and the note), _tables 20 (each table's first row, found in one pass of the
# file: quotes, fences, indented code and list items), ROW with the note of what was measured 10, _record 6 (which
# files are records, shared with the time check), _name 6 (a header's words under its marks), problems 5 (the call
# beside the time check, and the note's line), _cells 4, _BLANK 3, _WORKS 2, and one each for RULE, _QUOTE, _ITEM,
# _CODE, _STATUS, _EVIDENCE, _SOFT, _NOT and _POINTS; and 8 are the fourth place an entry gives its own time, a line
# that opens with what was done and then the time (STAMPS 5, _stamped 2 for a weekday that is not today's, and a
# line of the note above them). guards.py 226. Of them 210 are the account a site shows in a
# workspace's browser profile, on only where `browser_routing` names sites under `accounts`: _account_hold 35 (which
# steps put something into a page, a page the record does not show, one reading for a site, and the words of the
# holds), _account_shown 34 (the newest read of the site that settles its account, a line read as JSON only when it
# holds one of the principal's addresses, and a batch only when nothing after its read can move a tab),
# named_sites 15 (the map's shape), _where 14 and _on_site 8 (an address as a browser reads it, against a site and
# its page; _web_app is 5 fewer for it), accounts_misrouted 13 (the same reading at the turn's end), _note_account
# 12 and _account 9 (what a read showed, written down once and one writer at a time), _misrouted 12 (firm where
# the key names the account's page, a condition where it names the site alone), _everyone 10 and _principal 6 (the
# principal's addresses; the same-day rule is 2 fewer for it), _browser_workspace 9 (the session's workspace, for
# the guard and the reply check), _puts 9 (a key that only moves puts nothing), _steps 8 (the steps of a browser
# call and the page each acts on, shared with the messaging pages), _said 4 (a result's text; _tabs and
# _last_selection are 2 fewer each), _browser_call 2, PUTS and its neighbors with the rule's note 14, check_browser
# 1, and six blank lines. The other 16 are the second review of 5.11.0's two rules: check_send 4 and _judged_send
# 3 (one send judged at a time), to_a_person 2, _time_without_calendar 2 (a sub-agent's record, and the session's
# found by its id), and one each for PERSON, CARRIES, _reads_calendar, _calendar_read and check_outgoing. doctor.py
# 27: check_browser_accounts 24, its call 1 and two blank lines. reply_check.py 30: misrouted_accounts 12, _sender 6
# (the texts' own sender, run and not read), check 4, _result 2, unwatched_sends 2, FAILED 1, one import and two
# blank lines. approvals.py 14: alone 11 (one decision at a time for a thing that can go on either of two codes),
# one import and two blank lines. wait.py 5: past 1 MB the file of statements keeps its last 64 KB.
# 5.12.1 (2026-11-13): plugin 25, all in the knowledge-base connector's server.py, so that a client whose ID is a URL
# (ChatGPT, Codex) can be stored on Firestore: hashed_firestore_keys 23 (its def 1, an 8-line docstring that says why
# every key is hashed, two imports with the blank line between them and the one after them 4, the strategy class
# with sanitize and validate, the blank line between them and the one after the class 7, its return 1, and the two
# blank lines after the function) and oauth_storage 2 (the key and collection strategies passed to FirestoreStore).
# 5.12.2, core 30 more, all in doctor.py: json_in 12 (a listing read past the words a command prints before it, from a
# brace or bracket that opens a line, each tried until one parses; the installer's own reader is 5 fewer for it),
# harness_checks 8 (Codex is asked for the plugin's own marketplace, for which it fetches no remote catalog, and
# the whole listing before the plugin is called not installed, with what lets its fetch finish), _version_ok 3 and
# find_client 1 (a command that gave no answer in time is the Codex on the machine where no other install answers),
# LISTINGS 2, MARKETPLACE, CODEX_WHOLE and PROBE_TIMEOUT 3, and codex_entry 1 (a listing with no version names no
# folder). The plugin 12 more beside those, in the installer: plugin_entry 12 (the marketplace first, absent said
# only from the whole listing, a listing past its limit stops the install), install_plugin 3 (no second copy beside
# one from another marketplace), LIST_TIMEOUT 1, _uninstall 1 (the copy that is there), and _json 5 fewer.
# 5.13.0, core 125 more. sessions.py 121: what the principal typed is filed as a prompt in every shape a Claude Code
# transcript holds it, and a session is tagged with the projects it wrote into. _Session 39 (wrote 36 with the blank
# line after it: the projects a tool call's written files lie in, by the guard's own readers, with arguments kept as
# JSON text read as the object they are, the working directory a call names or the row's kept for a relative
# target, a project taken as a folder that holds its CONTEXT.md, and a reading that cannot be made counted; its
# call 2, and the working directory kept 1), _typed 24 (one text block as its records: a prompt, a slash command as
# it was typed with the words beside it, a reminder and then the typed words, and a system record for a row the
# principal cannot have typed), _queued 18 (a prompt typed while a turn runs, which the harness keeps as a queued
# command: its mode, its origin, and no tag of the harness's at its head where no origin is given), _reminded 13
# (the reminders a block opens with; one that holds the tag's own closing text ends at its last one), _claude 9
# (the two routed through _typed, a queued prompt filed at its own time, and the working directory), _machine 8
# (the approval reader's own test of a row the principal cannot have typed), SLASH 5 with its note, _codex 2 (the
# working directory), and one each for INJECTED (what the harness keeps of its bash mode), REMINDED and OWN_TAGS;
# _reminded, _typed, _queued and _claude are each counted with the two blank lines before them. guards.py 4:
# _shell_writes 3 (the readings it could not make, handed to a caller that counts them) and _file_targets 1 (Codex's
# own hook gives a patch under `command`).
# 5.14.0, core 198 more: what the doctor saw of each harness's hooks is written down, a hook that runs strikes
# itself from it, and the doctor says where the day's prompt check is on. doctor.py 70: _note_waits 27 (for each
# harness the run looked at, the hooks its check's own line names and the line itself; a harness not looked at keeps
# its entry, another release's entry goes where the run found no line of that harness, and a hook that ran after the
# run began stays struck), check_prompt_check 26 (each workspace's setting read as its day-end reads it, the
# defaults' own for a workspace the config does not list, a refused one a warning; with two blank lines), main 10
# (--waiting: the count whose guard has not been seen to run, or that nothing looked since the release changed) and
# run_checks 7 (when the run began, the rituals' config read for the prompt check's line, the note written last).
# hook.py 49: _unguarded_note 23 (the hooks not running when the doctor looked and not seen since, with the doctor's
# line, for each harness, and a harness seen under another release; with two blank lines), _ran 21 (a hook that
# runs strikes its own event, where its transcript is a file in its harness's own folder of them and the entry is
# this release's), main 2 and HARNESSES 3 with its two blank lines. paths.py 50: _waits 18 (the entries that say anything: sound in shape and
# in time, a day old at most unless another release wrote them), note_wait 18 (one entry changed under the note's
# lock from what the file holds then, the other left), waits 10, WAITS and HOOK_APPROVALS 2, and two blank lines.
# rituals.py 29: prompt_check 18 (the one reader of that setting for the day-end and the doctor: off, on with its
# folders and first day, or refused with which fault), is_day 7 (moved from the record script, which reads it here),
# config 2 (a workspace that is a string, a number or a list of things refused in words) and two blank lines. The
# plugin 53 more beside those: the context doctor 55 (cited_entries 44 with two blank lines, a citation counted where
# it names a session whose folder holds its meta.json, in the archive here or a cloned sessions repo, and the count
# kept when the config cannot be read; main 6, its call with two roots of one name told apart; render 4, its line
# and the one where no archive is here; CITE_DAYS 1) and the record script 2 fewer (prompts 3 more, the setting read
# where the doctor reads it; its day test 5 fewer, moved to the core).
# 5.14.1 (2026-11-13): plugin 5, in the knowledge-base connector. config.py 4: the collection prefix read once into
# its own name and refused when it begins with H_ or S_ (the name 1, the check 1, its message 2; the line that read
# it inside Settings stays one line). server.py 1: hashed_firestore_keys's docstring, which now says the library
# raised on the lookup, is one line longer.
# 5.15.0, core 62 more, in the note of hook approvals as its third review left it and in the doctor's reading of
# Codex's model cache. doctor.py 36: _note_waits 16 (a look that could not tell written down as that, with the line
# that says why, in place of what another release saw; a harness with no plugin dropped; a harness not found said
# for a day; the clock read under the note's lock), _model_cache 15 with two blank lines (the cache read by its
# first whole value, and known as unreadable where it holds none), check_codex_catalog 4 (a budget that cannot be
# told is a warning) and harness_checks 1 (Muse's own code for a plugin that is not there). hook.py 13:
# _unguarded_note 6 (what the doctor could not tell, no empty bracket, whose the approval is), _ran 4 (when it
# strikes, and that it does not wait), main 2 (the strike after the handler) and session_start 1 (its own event
# struck before the note is read). paths.py 13: write_json 6 (a temporary file of the call's own, removed when the
# write fails), note_wait 6 (a writer that will not wait, and that a change must not call it) and waits 1. The
# plugin 319 more beside those. The deadline sweep 253: collect 52 (the newest plan's commitments, the dated items
# with no ID, a date that passed unannounced on any copy, a ledger's rows and its view, the plan's day apart from
# the day what is closed is judged by, and a reader that fails on one file a gap for that file), commitments 47 (the
# entries and a table's rows under a heading that places commitments, a row's status under the header that names one
# or in its last cell, a row with a clock time), ledger_rows 38, main 25 (the text report's lines for each new list,
# and the evening job's count of passed dates), _status 14, CLOSED_ENTRY 10 with its note, _cells 9, COMMIT 8 with
# its note, passed 8 (the banner for dates that passed), parse_plan 7 (the day each Lapsed mark speaks of, and one
# dated ahead), _holds 7, _closing_line 6, UNFINISHED 4, _tool 3 (a banner's tool found on the PATH and run), two
# each for STATUS_CELL, UNDONE, LEDGER_CLOSED and declared (the records folders), one each for DONE, STATUS_HEAD,
# RELEASED, OTHER, FINISHED, PARKED, TICK and OWED_DAYS, and alert 1 fewer. The record script 58: commitments 43
# (the check a workspace turns on, its refusal with each kind's remedy, its line), cmd_record 10 (one read of the
# plans for a record of today, by the plan's day) and critical_deadlines 5 (the refusal names each source not taken
# in full). The repository's conftest 9 (no test reads a rituals folder named in the shell). The context doctor 1
# fewer (cited_entries: a folder is a session's where it holds its meta.json).
# 5.15.1, plugin 6 more: the connector's GOOGLE_AUTHORIZE_PARAMS 5 (the setting and its four-line note) and
# build_auth 1 (the argument that passes it), so Google shows its account chooser at every sign-in.
# 5.16.0 (2026-11-13): plugin 1,077 more, all in the daily rituals' scripts; the core is as it was. lapse.py 592, new
# (a lapse written in one step: the register's row, then the mark at the item): _run 129, its opening words and
# imports 75, came 42 (what came of a lapse, and which lapse, asked where the rows are more than one item's or the
# line holds another), standing 42 (the row a lapse already has, asked about and not guessed, a copy's in another
# plan included), locate 35 (the item read again by the sweep's own reader; a plan whose lines are counted otherwise
# refused), prepare 34 (the marked plan written beside the plan and read back before it is put in place, taken away
# on an interrupt), find 26, held_by 16 (a row still held by the item at its line), in_table 15, occupant 15 (what a
# line holds now), append_row 15, main 14 (a stop the system asks for taken as an interrupt), sweep_reads 11, lead
# 9, place 9, title_of 8, where_cell 8, pick 8, _gone 8, _title 7, day_of 7, _at 7, bears 7 (which gaps stand in a
# lapse's way), link 6, file_of 6, read_back 6, _cell 5, listed 5, Refused 4, and 13 for its ten constants and the
# runtime it names. lapse_review.py 221, new (the register read for a review): main 53, read_register 46, its opening
# words and imports 44, register_path 18, lapses 11, place 11, patterns 9, row_id 6, plain 6, lapse_key 6, Unread 4,
# and 7 for its five constants. plate.py 190, new (everything open for a seat in one list): build 75, its opening
# words and imports 39, main 28, within 20 (a folder by what the file system takes for it), merge 19 (the copies of
# one item), newest 4, and 5 for its three constants. The deadline sweep 36: collect 22 (a link that hides nothing,
# of the same kind, is listed and is no gap; a declared folder's gap says how many files it holds that the sweep
# could read; a ledger's unread rows are counted by ledger; two gaps say whose they are; the dated items ahead say
# their plan's day), gap 5 (whose line a gap is on), item_blocks 5 (a field written as a list entry is its item's
# only beneath it) and parse_plan 4 (a gap on an item's own lines). The record script 38, in the reader of a plan's
# choices, which now says the line each choice opens on: _plan_lines 20 (each line it reads, by the plan's own line
# past its fenced blocks), _located 54 with _items 44 fewer (the reader under a name that also gives the line,
# _items its wrapper), and open_choices with the lines about it 8.
# 5.17.0 (2026-11-13): core and plugin 219 more, in the session archive, so a record's number names the same record
# for good. sessions.py 213: in _Session, seed 44 (a Mac with no archive of a session begins it from a synced copy:
# the copy in this Mac's workspace and month, its numbers kept, its own numbered past the other Mac's next, and read
# without writing for peek), read_again 17 (a session read again from its start, passing over what is held as today's
# reader would write it, numbered past the archive's last line), held 5 (a number written as words counts for
# nothing), flush 2 and __init__ 2 (the next number in meta.json, and the copy's gaps), emit 1; then _as_today 19 (a
# held record as today's reader would write it), _pulled 17 (a sync's pull, before it writes and before it pushes, and
# a failed rebase undone), in_time 16 (records in the order said), no_record 12 and given_here 11 (what show --seq says
# of a number given on another Mac, and of one given here), _blobbed 11 (a long text kept as emit keeps it, shared with
# _as_today), _when 11 (a time read whatever its fraction), _same 10 (what a record is, its source included),
# export_file 10 (a reading again where the archive is ahead of its state or the transcript was rewritten smaller),
# _moment 9 (recent's order), _write_synced 9 (a copy another Mac numbered or extended is not written over),
# _sync_workspace 8 (a refusal for one session, the pull first), Diverged 4, around 4, export 2, peek 2 and mask 1 (a
# named policy that cannot be read refuses), with _rebuild 14 fewer (nothing is moved aside). cli.py 6: the sessions
# command 5 (show says a number this Mac gave as that, and one that names nothing, with why) and the parser 1.
# 5.18.0 (2026-11-13): core 55 more and plugin 62, so the desktop app's local agent-mode sessions are archived and
# guarded. paths.py 31: desktop_agent_roots 25 (their projects folders, read level by level, a folder that cannot be
# listed said) and desktop_dir 6. sessions.py 13: natives 8 (those roots, and what of them could not be listed) and
# _identity 5 (a desktop session named with its own folder). guards.py 11: _claude_parts 12 (a path's parts below the
# CLI's projects folder or a desktop session's, by its words alone) and _protected_roots 1, with _own and _material one
# fewer each. The repository's conftest 7 (no test reads this Mac's desktop sessions).
# 5.19.0 (2026-11-13): core 356 more and plugin 356 (plan item 13.5, parts 1 to 3, with the 23 findings of its first
# review round), so a record no commit holds yet leaves this Mac with something. checkout.py 150: snapshot 38 (the
# claim's own untracked files first, every one of them not kept named, a file holding a credential left out),
# _tree_commit 28 (one commit through a temporary index for every snapshot; a file git refuses is left out and the rest
# kept), _staged_commit 17 (what the index held, as the snapshot's last parent), _holds 12, the module's constants 10,
# _changes 9 (git that cannot read is said; Finder's files are no record), _append 9 (a lock, and the journal's lines go
# with their snapshots), _stamp 8 and _commit 6 (no identity needed, the present time), _run 8 with _git 3 fewer (bytes,
# no newline translation), Unreadable 4, snapshot_paths 3 and dirty_under 1 (a repository inside a claim). doctor.py
# 119: unsaved 46 (every branch, names as written, a folder removed whole), check_fetch 31, check_unsaved 16,
# unsaved_hours 10, main 10 (--unsaved) and run_checks 6. sessions.py 46: fetch 26 and _fetch_one 20 (no FETCH_HEAD,
# git's own reason, nothing asked). credentials.py 37: the commit check's patterns moved word for word (commit_check.py
# 15 fewer) and held 9. cli.py 18: release 6 (refused when git cannot read), journal 6 (byte for byte; what was not
# kept), claim 4 and sessions 2. hook.py 1.
# 5.20.0 (2026-11-13): core 311 more and plugin 327 (plan item 13.5, parts 4 and 5, through two review rounds, and the
# unsaved count narrowed to what is actionable). board.py 94: carried 37 (a project's inbox read as records: a regular
# file of at most 64 KB named as a message, never through a link, its header checked), undelivered 22 (no other session
# here has read it, not carried before), carried_text 12, carried_ids 11 (names alone, for each prompt), mark_carried 8
# and constants 4. project.py 64: _carry_out 46 (each project named when it cannot be carried; never stops a handoff),
# carried_note 9, _mark_carried_out 8 (counted once its file is committed) and handoff 1. rituals.py 64: _machine 13,
# host 13 (a name two Macs never share), read 13 (every host's file, safely), hosts_folders 10, _moment 8 (a real moment
# across time zones) and is_record 7. sessions.py 39: _ritual_history 38 (a host's file, whole, committed alone; never
# holding the push) and _sync_workspace 1. hook.py 24: _carried_since 19 (told once at a prompt) and the starts 5.
# doctor.py 14: _unsaved_repo 32 and live_claims 7, with unsaved 25 fewer (read side by side). cli.py 12: inbox 12 (the
# words quoted, twenty at a time). ritual_state.py 16: carried_by 12 and imports 4 (plugin only).
# 5.20.1 (2026-11-13): core 62 more and plugin 70, so the deploy guard holds neither a syntax check nor too little (a
# seat's report, and its fix's review). guards.py 59: _no_exec 21 (a shell's options read in order up to its script:
# -n and -o noexec on, +n and +o noexec off, an unknown option reads the script), _alias_deploys 12 (an alias read for
# what it runs), _script_file 9 (`.`, `source`, `builtin source` and `--` read; one too large to read said so), _bound
# 8 (what an approval binds to, said in the hold), the option lists and the too-large mark 5, _script_deploys 3 and
# check_deploy 1. The repository's conftest 8 (no test reads this Mac's synthesis home, whose sessions repos hold its
# ritual history since 5.20.0). wait.py 3 and cli.py 1: who watches is read before a message is sent (a race CI met).
# 5.21.0 (unreleased): core 105 more and plugin 233, so one approval in Codex lasts through releases where the person
# chooses that (plan item 13.7, part 2: setup.py plugin --codex-user-hooks). doctor.py 100: check_codex_trust 25 (the
# user-level hooks judged by their own keys, the plugin's switched-off copies taken as intended; a copy left on, a
# declaration unlike the plugin's and a hooks.json Codex would not read named), codex_user_entries 20 (the hooks of
# Codex's own hooks.json that run the stable hook, by Codex's key), codex_hooks_problem 19 and CODEX_HANDLERS 1 (what
# Codex reads of a hooks.json, which is all of it or none), read_toml 10 (a strict reading that names the first line it
# cannot place), codex_user_declaration 7, calls_stable_hook 4 (shared with check_hooks_wired, one fewer) and _declared
# 3, and spacing 12. paths.py 5: codex_home 3 and spacing 2. The plugin's 128 more (setup.py): codex_user_hooks 60
# (declare, keep in step, take out; a file that cannot be parsed refused before anything is written), _switches 22 (a
# marked line per key in that key's own table), _replace 15 (a harness file written whole after its backup, with
# configure_codex 8 and configure_claude 7 fewer), _state_tables 10, _setup_wrote 5 (setup's own groups by their text),
# install_plugin 5 (every Codex install keeps the declaration in step), _uninstall 4, main 3 (the flag), the two marks
# 2, configured_ref one fewer (paths.codex_home), and spacing with the section's comment 18.
# 5.21.0 (2026-11-14): guards.py 4, Messenger inside facebook.com (its page and the pop-ups on every page) and
# Instagram in the browser's messaging sites: a comment line and three lines of five entries.
# 5.21.0, the release's own count: doctor.py 8, waits_on_person 6 (signature, a docstring of three lines, the test)
# and ASKS 1 with a blank line: an approval line that names a fault of setup no longer reads as waiting on the person.
# 5.21.0, a guard that cannot answer holds the call in Claude Code (the PreToolUse handler's "onFailure": "block"): core
# 30 more and plugin 38. doctor.py 30: check_claude_fail_closed 15 (the plugin's guard without the setting fails, a
# Claude Code older than 2.1.295 or one that names no version warns), claude_version 8 (`claude --version`, bounded),
# CLAUDE_ON_FAILURE 1, harness_checks 0 (the hooks file read once for both lines, one line fewer, and the new line) and
# spacing 6. setup.py 8: _hashes 3 and spacing 2 (Codex's hashes of setup's own groups, before and after), the note that
# an approval stays 3, and the event filed under it 0 (one line changed).
# 5.21.0, review round 1 (2026-11-14), the doctor: core 104 more and plugin 104. doctor.py 98: check_codex_trust 23 (hook
# state held inline named; an event covered in part judged as the plugin's, with advice by setup's record; an event
# declared twice; setup's switch with nothing covering its event, and an unreadable hooks.json while the option is on,
# as faults), codex_switch_lines 16 (setup's switch found by its table, key, value and mark, however spaced), _assign 9
# and read_toml 5 (the strict reading refuses a key set twice and any table or key inside a value or another header's
# table; lines end at line feeds alone), check_codex_hooks_file 7 (the person's own unreadable file, a warning of its
# own), calls_stable_hook 7 (the stable hook as the program a command runs, never a mention), _text 5, codex_covers 5,
# codex_hooks_key 4, check_hooks_wired 2 (its own looser test of the plugin's files, back), the shlex import 1,
# SETUP_MARK 1 and harness_checks 1, and spacing 12. paths.py 6: codex_hooks_record 4 and spacing 2.
# 5.21.0, review round 1, setup: plugin 112 more. setup.py 110: codex_user_hooks 16 (setup's own known by its record;
# a narrower declaration of the person's keeps the plugin's copy on; the edit read back before it is written; on,
# hooks.json first and off, config.toml first), _write_all 14 (a write that fails midway puts back what was written),
# _replace 13 (through a symlink to its target, the file's mode kept, no temporary file left, a file changed meanwhile
# refused), _codex_state 12 (hook state held inline refused), _switches 12 (setup's own lines alone go, found however
# spaced; a quoted `enabled` found), _toml_problem 12 (the strict reader, and tomllib where Python has it), _step 8 and
# setup_plugins 2 (the option's step apart from the install: off needs no network, a refusal hides nothing),
# _restore 7, codex_user_hooks_on 6 (the option on by a switch or the record, never by the mark's words),
# configure_codex 3 (nothing written into a file that does not parse), _uninstall 1 (the declaration out first, or
# nothing removed and exit 1), the stat import 1 and _UNREAD 1, with _setup_wrote 5 and install_plugin 5 fewer, and
# spacing 12. release.py 2: install_and_verify keeps the option in step with the folder it verified.
# The two merged (2026-11-14): the fail-closed work's 8 setup.py lines sit in round 1's rewrite of codex_user_hooks as
# _hashes 3 with spacing 2, its note 2 and the event filed under it 1; the ceilings are the sum of both counts.
# 5.21.0, a guard that cannot start or crashes holds the call in Codex and Muse too: core 4 more and plugin 6. doctor.py 4:
# codex_user_declaration 2 (the plugin's own command kept where it runs the stable hook, so the user-level guard carries
# the failure tail; its docstring one line longer) and check_claude_fail_closed's docstring 2 (what holds in Codex and
# Muse now). setup.py 2: the note that asks once again for the approval of a declaration whose hash changed.
# 5.21.0, after the release's first review round: guards.py 27 more. PUBLISHES 5 with its two lines of comment (a click
# on Post, Comment, Reply, Repost, Share, Publish or Submit on a messaging site waits, unless its summary says it only
# opens a box); WEB_MESSAGING 7 (a site is its host and every host under it, the short hosts that land on one, the new
# addresses of Teams and Outlook, X's chat and pages, Messenger's channel on every facebook.com host, every other page of
# the four sites marked, and every Gmail page holding Return as Google Chat's pop-ups do, on a line of its own); _web_app 1 (its docstring, the match now _on_site's); _steps 2 (with `keep`, which only the
# send guard passes, a navigate that names no host keeps a messaging site's page; the account check still takes it as
# unknown); _pages 1 (whether a box on every page may be a search); check_desktop 11 (10 for the
# words of a call that only types on those pages, which go on the principal's code, and 1 for the pages read beside apps).
# 5.22.0 (unreleased): plugin 248 more and the core as it was, for the sharing standard (plan item 14.1), which ships
# no phrase list (the principal's ruling of 2026-11-14). sharing_scan.py 162, new (the policy's backstop scan): main 37
# (one way of choosing lines, a refusal with its reason and exit 2, a held line named by file, line and phrase only,
# the summary), its opening words 17 (the shebang and the docstring with its three commands), read_contract 17 (the
# contract checked whole, then no policy, a policy that is not there and no phrases, each refused with what to do),
# added 19 (the lines a range or the index adds under the bundle, by their new numbers; a move read as a deletion and an
# addition, so a file moved in is judged whole; a binary file marked), whole 14 (every line of the named files and of
# the files in the named folders, a file holding a NUL byte marked, .git passed over), unjudged 7 (the policy, the
# contract, a path outside the bundle and a file that is not text), imports 6, matcher 5 (a phrase where a word starts,
# in any case, with any run of spaces between its words; one of five characters or fewer a whole word), git 5 (git's
# own message when it fails), the bytecode guard, the path beside it and kb_config 3, SHORT and HUNK 2, Refused 2,
# count 2, the entry point 2, and 24 blank lines between them. kb_config.py 81: adopt_sharing_policy 46 and the two
# blank lines after it (the policy named with the phrases given or with those the contract lists, never with neither;
# the template written where the contract says and never over a file that exists; the keys the contract lacks added
# after its confidentiality line at its first key's indent, every other line kept; the result read back and validated
# before anything is written, so no policy is left named with no phrases; a contract it cannot change safely refused,
# with the lines to add by hand), validate_config 11 (any other key refused at every level 4; the phrase list a list of
# phrases, and at least one while a policy is named, the error naming both ways out, 7; the policy's path read in the
# loop that reads the other two paths), main 10 (adopt-sharing-policy read first, with its repeatable --phrase, its
# lines and its exit), KEYS 7 with its two-line note (every key the contract names, by the mapping that holds it),
# POLICY and TEMPLATE 2, check_paths 2 (a named policy must be there) and the re import 1. workspace.py 5: the policy's
# template seeded from synthesis-kb-edit's, not a copy, 2, and the line saying it is not adopted and how to adopt it 3.
# 5.22.0 (unreleased): plugin 344 more, the core as it was (plan item 12.1, ruled 2026-11-14: five collections, each a
# plugin without hooks, beside the whole set). build_collections.py 299, new (each collection built from the flat folder
# into a folder of its own, and the branch the release publishes them on): verify 51 (what fails a built folder: a skill
# in no collection or in several, a dependency out of bounds, a file that is no manifest, license or file of the
# collection's skills, one that differs from its source, a hook, a skill or license missing, a manifest's name, version
# or dependency, the Muse list, a file in no folder, the two marketplaces), its header and imports 41 (the docstring 30;
# the imports 11, with the bytecode guard, its own folder on the path and the directory package's code), main 39
# (--check, a folder written whole from the commit or not at all, its one line), manifests 17, bounds 15 (a dependency
# outside a skill's own collection and the core, or outside its own folder where its scripts load it), marketplaces 15,
# tree 15 (the folders as a git tree, through an index of its own), build 14, homes 13 (each skill's one collection, from
# its frontmatter or awaiting_room), read_spec 11, category 6, the constants 6, hooked 5, described 5 (one description
# for the manifests and the marketplace entry), sources 4, order 3, text 2, the entry point 2, and spacing 35. release.py
# 41: collections_head 17 (the commit the branch moves to on a remote: its head when that holds the folders, else a
# commit on top), collections 14 (built and checked before the tag), publish 4 (the branch in the atomic push and its
# read-back), the import 1, the docstring 1, spacing 4. build_directory_package.py 4: tracked 14 (a package's files,
# now read for the collections too), with carried 12 fewer, and spacing 2.
# 5.22.0 (unreleased; 2026-11-14): plugin 769 more, all in the new skill synthesis-message-exports; the core is as it
# was. import_messages.py 769, new (a message export the principal authorized, read whole and checked before anything
# is written, into one private transcript per conversation; standard library only): main 57 (the arguments, the
# refusals made before anything is read, the writes and the report); read_export 57 (each file's kind, every
# conversation read before any write, what is unknown kept for the listing, two ids that would share a file name
# refused); Zip 43 (read in place: an entry that could lead outside, a link entry, a name given twice or a member over
# the limit refuses the archive); plan 40 (new, extended or unchanged, reading only the transcripts this export would
# write; a secure-storage id that now names other people is not merged); parse_transcript 37 (an earlier transcript
# read back by its fences, an edited one left alone); Folder 35 (walked without following links, refused if it holds
# one); classify 35 (a file's kind by its place in each layout); its constants 35 (the sections, layouts, media kinds,
# limits, known fields and the characters that hide themselves); secure_conversation 26 (the secure-storage shape,
# its timestamp unit decided per file); message_block 24; keyed 23 (a message named by its time and a digest of what
# it says, so a re-import adds only new messages); dyi_message 21; render 21; dyi_conversation 19; listing 19 (file
# names and sizes, never text); write 18 (whole or not at all); its docstring 15 and imports 14; read_transcript,
# secure_message, since_of and uris 12 each; messages_root and safe 11 each; open_export 10; inline, reactions_of and
# repair 9 each (repair: the Latin-1 escape quirk undone only where it round-trips); Refused and Unknown 8 each;
# checked_times, code, duration, fence (more backticks than the text holds), in_time_order, load, text_of and visible
# (hidden characters shown) 7 each; Unreadable 6; day_heading, kind_of, participants_line, shown and tally 5 each;
# moment, stamp, too_large and whole 4 each; the __main__ guard 2 and the opening two lines 2.
# 5.22.0 review round 1 (2026-11-14): plugin 157 more, all in the message exports' import_messages.py; the core is as
# it was. R1-10 4: keyed 2 (the key leaves out the sender's name and an attachment's folders) and parse_transcript 2 (a
# transcript of an earlier format left alone). R1-11 43: plan 18 (a secure-storage conversation goes to the transcript
# holding its messages; one in two transcripts, or two for one transcript, skipped), holders 17 (each secure-storage
# transcript in --out read back), read_export 4 (named by display name and first message, never by index) and slug 4.
# R1-12 27: fixer 11 (the repair decided once for a whole file), strings_of 9, as_written 4, and the repair passed to
# the readers 3 (dyi_message, dyi_conversation and secure_conversation 1 each). R1-13 25: Zip 10 (vet: method and
# ratio from the archive's directory), read_export 9 (count, total and each file's size before the first read), Folder
# 3 and the three bounds 3. R1-23 16: the hidden and kept characters 6, visible 5, hidden 4 and unicodedata 1. R1-24
# 11: within (each existing ancestor compared by its identity on disk). R1-26 31: redacted 15 (each name replaced by a
# token keyed for one run), listing 6 (the caution), main 3 (--listing-redacted), the redaction key and the names a
# listing keeps 4, hmac and secrets 2, shown 1.
# Merged into release 5.22.0 on 5.21.0 (2026-11-14): the ceilings are 5.21.0's (core 14924, plugin 38171) and what
# each 5.22.0 paragraph above adds over 5.20.1's: plugin 248 for the sharing standard, 344 for the collections and 769
# for the message exports.
# 5.21.1: guards.py 1, the comment's third line: a click on a control that publishes waits on every page, since a
# public review went out on a site that is no messaging site through a click on Submit rating.
# 5.21.1, after the second review of 5.21.0: guards.py 76 more. The summary rules 38: PUBLISHES with effect-first verbs,
# any form of a click verb and a word or three before the label, and Tweet and Done (3, as before), OPENS 3, POSTS 1,
# ROUTINE 2 and MESSAGE_WORDS 1 (a click that only opens or closes a box, a sign-in or a search, passes), the page-script
# patterns 8 (WRITES, SCRIPT_ACTS, SCRIPT_SENDS, SCRIPT_ROUTINE and their comment), the comment 5, _publishes 9 and
# _submits 12 (Return, or Space or Return after Tab), less the 6 lines of 5.21.1's pattern. _released 15 (the words the
# typed-words code released, shown in the next send's hold from that page). check_desktop 12 (the key rule, page scripts,
# a register hit on a page that is no messaging site going on the send's code, typed words kept out of the record).
# _browser_item 8 and _desktop_actions 2 fewer (a form fill and a page script alone reach the guard), BROWSER_STEPS 1,
# WEB_MESSAGING 3 (Gmail, Outlook and Google Voice by the hosts typed), and _pages 1 (a local app's page).
# Then 2 more, NAMES_POST and its comment, for Rajiv's ruling of 2026-11-14 ("Skip typed text that names no post"): off a
# messaging site, typed words then a key that submits wait only when the call names a message, comment, review, post,
# reply or tweet.
# 5.21.1, review round 2 of 5.21.0, setup and core: core 94 more and plugin 129. doctor.py 48: stable_rest 14 and
# STABLE_SPELLINGS 2 with their spacing 4 (the stable hook as the program a command runs, spelled as sh finds it: a
# quoted ~ or a single-quoted $HOME names no hook), calls_stable_hook 6 fewer (it asks stable_rest), _runs_as 9 with
# spacing 2 (a user-level group covers the plugin's only as its own invocation, the guard's with its fail-closed
# tail), claude_installs 11 and oldest_claude 4 with their spacing 4 (every Claude Code on the Mac, the oldest judged),
# check_claude_fail_closed 1 (the oldest one's path where there are several) and harness_checks 3. hook.py 29:
# GUARD_SECONDS 1, _Late 2 and _late 2 with their spacing 6, and pre_tool_use 18: its docstring 4, the deadline set 4
# (signal's import with its blank, the handler and the timer) before the guards load, the try 1, the held answer past
# the deadline 3, the timer cancelled and the handler put back 3, and an unreadable config's answer 3 more (kept, not
# returned, so it prints once the timer is cancelled). install.py 13: InUse 2 with spacing 2, and uninstall 9 (the
# runtime stays while Codex's own hooks.json runs it: its docstring 3, the check 3 and the refusal 3). cli.py 4:
# cmd_uninstall says the refusal and exits 1. setup.py 35: codex_user_hooks 14 (declares only where the stable hook is
# in place 4; each event left running twice named, with what two guards do to an approved call: its lists 1, the event
# filed 1, the words 2, the narrower declaration's note 1 longer and two notes of 2 each; a CRLF hooks.json kept CRLF 1),
# main 2 (the runtime installed before any plugin), _persons_calls 6 with spacing 2, and _uninstall 11 (the person's
# own declarations keep the runtime, nothing removed and exit 1, 6; a declaration made meanwhile, 5).
# The coordinator's ruling on review round 2 (protective automation fails closed): a user-level guard covers only with
# the fail-closed tail. _runs_as's condition and docstring change in place: no line more.
# 5.22.0, the guard's time: guards.py 2 in _placed (the script's rebinding searched once, not for each character;
# a 1,700-character heredoc of substitutions had taken the guard 13 s, past the hook's 5).
# each 5.22.0 paragraph above adds over 5.20.1's: plugin 248 for the sharing standard, 344 for the collections, 769
# for the message exports and 157 for their review round 1.
# 5.22.0's review round 1, the sharing standard's findings (2026-11-14): plugin 252 more, the core 1 of them.
# kb_config.py 63:
# adopt_sharing_policy 20 more (the template written first and the policy named only once it says who reads it, a
# folder at the policy's path refused, a key left null or empty replaced in its place, the contract's own line ending
# kept, the key the read-back found otherwise named, and the configuration gate run on the result), spelled 15 with its
# two blank lines (each part of a path as the disk spells it), check_paths 11 (a path spelled otherwise on disk; a
# named policy still the template as written), validate_config 5 (an unknown key's way out, with a close match; the
# unread_allowed globs), UNFILLED 4 with its two-line note, unfilled 4 with its two blank lines, the three imports 3
# and KEYS 1. sharing_scan.py 188 more (350 now): main 42 more (79: --message, the range read from the revisions
# it names with its commit messages, the index and HEAD for staged scans, the configuration gate before a whole-file
# scan, links listed, the phrases a change takes out named), rules 27 (the stricter of the contract under review and
# the one before it: both phrase lists and bundles, only the exemptions both grant; read_contract's 17 gone), hits 23
# (a phrase in a judged line or wrapped onto it, forms made only for the lines judged), judge 22 (a file's new name,
# its lines, the contract's values, or a hold for a file that is not text), walked 20 (links never followed, .git
# passed over; whole's 14 gone), changed 14 (each file a change adds or alters, read as it now is, with --text; added's
# 19 gone), values 13 (the contract's keys and strings, the phrase list left out), ready 10 (a named policy there
# and filled in), canon 9 (NFKC, no format characters, one apostrophe and hyphen, separators and CamelCase read as
# words), text_of 8 (UTF-8, or UTF-16 with its mark), tracked 8 (a bundle git tracks files under), contract_at 7,
# matchers 6 (matcher's 5 gone), message 5, blob 4, the constants 6, the docstring 3 more, three imports 3,
# unjudged 2 fewer, count's 2 gone, and 18 more blank and comment lines between them. The core's 1, install.py:
# STABLE_SKILL_SCRIPTS carries synthesis-kb-edit, so the hooks the standard prints find the scan in the stable runtime.
# 5.22.0's review, round 1 (2026-11-14): plugin 191 more, the core as it was (findings R1-3, R1-20, R1-21 and R1-22, the
# collections). build_collections.py 173: verify 37 (a script that cannot start in its collection unless named, an import
# inside a function with nothing to catch its absence, a stale name, a carried module that imports the rest of the
# runtime, a carried file missing, out of place or changed, a path into another collection's skill unless named, and a
# link left leading out of the folder), runtime_imports 21 (the runtime modules a file imports as it starts and inside a
# function, read from its syntax), needs 12 (through the modules beside it), impure 11, relink 10 (a link that would
# leave the folder pointed at the file at the tag), reaches 9 (a path into another skill's folder in a string of the
# code), leaving 8, guards 6, build 5 (the carried runtime files and the links), docstrings 5, imported 5, sources 4 (the
# runtime's files and every tracked path), ancestors 3, carry 3, catches 3, the constants CARRIABLE, CAUGHT, PRESENT and
# LINK 4, the imports of ast and posixpath 2, and spacing and a comment line 25. release.py 8: collections_head 8 (the
# commit takes the release commit's identity and time, unsigned, names it, and is made once for each head).
# context_doctor.py 6: repo_state 3 and cited_entries 3 (without the runtime's claims log or session archive, each says
# what it cannot tell). local_messaging.py 4: _close 4 (without the runtime's approvals nothing is closed, in one line).
# M37 part 4, one approval for a reviewed batch of sends (2026-11-14): core 410 more, plugin 410, each function counted
# with the two blank lines before it. sends.py 251. The file's checks: read_batch 13 (a key given twice, a number JSON
# does not have and a file over 1 MB refused), _unique 8, _no_number 4, checked 16 (one shape, 1 to 50 entries, none
# repeated) and _entry_problem 19 (the three kinds, each with nothing else). conversation 12 with CONVERSATIONS 2 (a
# Messenger chat's page: its encrypted and plain forms and the two sites four conversations). batch_digest 5. The
# state: _batch_file 4, _whole 13 (its digest its name and its hash, its spent marks its own, at most 12 hours), batches
# 10, open_batch 20 (a batch granted again keeps what it sent, an earlier state that cannot be read is refused, records
# a month past their grant pruned), close_batches 10 and batch_spend 14 (under the guard's lock, each entry once). The
# matching: _plain 9, _same 5, call_entry 13 (a connector call whole; the messages sender's handle or members and text)
# and browser_entry 5. Asking: batch_asked 11 with VALUED 3, _cli_words 11 with window_asked 4 fewer (one reader of the
# CLI's words for both), batch_refusal 11, batch_listing 15 with ADDRESS_KEYS 2, and describe_batch 6. HANDLE 1, KINDS 2,
# the section's notes 10 and the hashlib import 1. cli.py 38: _batch 30 (prints; --show opens nothing; the command spends
# the grant itself), cmd_sends 5 (close ends every batch, status lists them) and parser 3 (the file, its late name and
# --show). guards.py 121: check_desktop 26 (the batch looked at after every check and before the window, a time in its
# words held as in any message, the code that releases a matched call spending its entry, the box's record kept),
# _talks 28 (a browser call's steps read in order: one focus click, the clearing, the words with their line breaks, one
# send last, and any scroll, script or navigation between), _unsent 13 and _box 10 (a file, a drop or a paste a call left
# on a conversation's page, forgotten when a send goes from that one page), _chord 5, the constants LOOKS, CLEARS,
# LINE_BREAK, PASTES and FOCUSES 5 with UNSENT 6 and their note 4, _judged_send 10 (the batch after every check and
# before the window, never for a file's bytes or a meeting on today, its entry spent with the code for a time),
# check_outgoing 10 (`synthesis sends batch` held for exactly its digest; a held window or batch code no longer lets the
# rest of the line through unjudged), check 3 (an upload into a conversation's box recorded) and SELF_GRANT_CALLS 1
# (open_batch, batch_spend and _batch_file).
# The batch's review round 1 (2026-11-14), 18 findings: core 110 more, plugin 110. sends.py 94: cli_calls 27 (every
# `synthesis sends` of a command's words read with the CLI's own parser) in place of window_asked 13, batch_asked 11,
# _cli_words 11 and VALUED 3; composer 21 (the composer check's own report in a result, quoted or not, exactly one),
# COMPOSER_CHECK 7 and COMPOSER_MARK 1 with their note 2, KINDS 1 more (the members kind); checked 8 more (a control
# character other than a newline refused, one entry for each conversation), _controls 9, _escaped 4 and _shown 6 (every
# listing quotes each text, each hidden character as its code), _entry_problem 5 more (canonical addresses only; the
# members kind with its service and chat), batch_listing 2 more; the grant and the spend: _whole 1 and open_batch 2
# more (the granting session, the code and when it was asked), batch_spend 8 more (the granting session alone, the
# spends ledger, the principal's code in the session's record each time), _spends 12, _spends_file 4 and _backed 12;
# call_entry 2 fewer (the sender's own approval, whole); describe_batch 1 (the ledger's spends in its count); the
# unicodedata import 1. guards.py 4 fewer: _checked_box 44
# with CHECK_SECONDS 3 and its note 1 longer (the box read by the composer check, then one plain Return or Send click
# on that tab of that browser within 60 seconds), _fetches 8 and FETCHES 3 (nothing a connector fetches or reads is
# covered), check_outgoing 10 more (each sends command of a line, the unreadable one's code, a file only with `sends
# batch`), _judged_send 1; less the one-call matcher, _talks 28, _unsent 13, _box 10, _chord 5, UNSENT 6 and LOOKS,
# CLEARS, LINE_BREAK, PASTES and FOCUSES 5, with check_desktop 4 fewer and check 3 fewer (the record of earlier pastes
# and uploads). cli.py 14: parsed 17 (the parser the guard reads with), _main 6 fewer, _batch 3 fewer (no own-terminal
# shortcut: the code from any terminal), cmd_sends 6 more (a file only with `sends batch`; composer-check). approvals.py
# 6: grant (a live grant's code and when it was asked, which the batch keeps).
# The composer check on Messenger's live box (2026-11-14): core 7 more, plugin 7. sends.py 6: COMPOSER_CHECK 3 longer (the
# one box by its label, placeholder or Lexical editor, `ambiguous` for two; the composer placed by its send or attach
# control, `unknown` without one) and its note 3. guards.py 1: _checked_box reads the box's text as Lexical writes it.
# The click form of a batch's browser send gone (2026-11-14; the composer's neighbours send too): core 2 more, plugin 2.
# sends.py 3: batch_refusal says how a Messenger entry goes (one plain Return after the check; a click waits for its own
# code). guards.py 1 fewer: _checked_box 2 fewer (the click form gone) and the note above it 1 longer.
# 5.22.1 (2026-11-14): core 209 more and plugin 209, after a review wrote the principal's prompt into a transcript and
# the grant into the state with one line of Perl's File::Copy, which the guard's list of writing calls did not know, and
# opened a send window from a faked terminal. guards.py 210: the section's comment 7 and its constants 8 (UNREAD 2, the
# interpreters the guard does not read; EDITORS 1; AWK_SAFE 1, the awk options that write nothing; CANDIDATE 1, a path
# in code; SPELLINGS 1, each folder's spellings compiled once; 2 blank lines), Unproven 5, _code_of 11 (a script file's
# text, never a program's bytes), _sed_scripts 18 (each -e, else the first operand; none read from -f), _sed_writes 26
# (w, W, e and an s flag that writes or runs, past addresses, the parts of s and y, text, labels and file names),
# _unread 35 (which programs run text the guard cannot read, and the script file each runs: Python left to its reader,
# synthesis's own module and json.tool given one file passed, a shell's script on the line passed, awk and sed by their
# options and scripts, an interpreter, an editor, a program run by its path), PROOF_LIMIT 3 and _proven 11 (a Python script file of 16 KB or less, proven by the reader and never
# refused on that reading), _spells 48 (a folder named in any spelling: its path in any case, its path below the home
# folder however joined, a variable that holds it, a folder above it or a place inside it, a path through `..` or a
# link, a folder above it handed whole), check_self_grant 20 more (every reading's refusal first, then the hold: the
# code filed and spent for exactly that command and folder, or the reason as a refusal for a command a Python program
# starts), _self_grant 9 (the files the line writes 2, the program, its script and what it names, standing in the state,
# the board or the archive included, 4, a script file that makes a grant or opens a window 1, the hold's reason 2),
# BUILT_CALLS 2 and its check in _python_writes 4 (a call reached by a name the program builds, through a module's own
# table or `__dict__`, handed on, or into C; an object's own `__dict__` is read as before), and check_outgoing 3
# (every window request in a line collected 1, a code asked for each that waits 2). cli.py 1 fewer: the own-terminal
# shortcut's condition is gone and its comment says why in as many lines.
# 5.22.1's review, round 2 (2026-11-14): core 20 more and plugin 21. guards.py 21: a git read a Python program spells
# whole is a read wherever it is pointed 5 (its words, git's own options and the value -C takes 2, the read subcommand
# with no option that writes or runs 2, the pass 1); EXTRACTS 3, the archive tools and the word that says each unpacks;
# _spellings 6 (the spellings and the folders above each protected one, kept apart from _spells so the handed-path
# rule reads the same folders: its signature and docstring 3, the return 1, 2 blank lines); an archive tool unpacking
# where it stands in such a folder or a protected one 3; a folder above a protected one handed to a program the guard
# does not know 4. sessions.py 1 fewer: the lost-transcript gate's own-terminal shortcut is gone, its docstring
# rewritten in as many lines. provenance_scan.py 1: its git helper's five lines become five that spell each read whole,
# and the docstring gains a line saying why.
# Review round 1 of 5.22.1 (2026-11-14): core 210 more and plugin 210, for its nineteen findings and the coordinator's
# rulings (a command that names a protected folder passes only when its program is a known reader; brace lists and
# every redirect form; programs judged by their text, failing closed; Python isolated from the agent's modules; the hold
# on time and bound to the scripts it runs). guards.py 203, each with the blank lines after it: _braces 26 (brace lists
# as bash and zsh expand them, nested, with sequences, under a cap), _sed_writes 25 more (a sed program read with
# certainty: bracket expressions as BSD sed reads them, any command or flag it does not know taken to write), _regular
# 21 (a regular file read without waiting, bounded), _shipped 18 (the installed plugin's own scripts: the guard's
# folder, the synthesis home, or a harness's plugin folder whose guard is this one byte for byte), _awk_reads 17 (an awk
# program with no redirect, pipe or system), _proven 13 more (each script proved once a call under a cap and the call's
# deadline, and no planted module beside it), _git_reads 13 (git's read subcommands without options that write or run),
# _python_writes 10 more (a writer handed on rather than called, sys.modules, a started command's wait carried, a
# refusal preferred), _unread 8 more (every program not known to only read is named; open runs what it opens), _self_grant
# 8 more (each command's words judged for what they name, a script file outside the plugin using synthesis's code, a
# line it cannot read), _piped 8 (what cat pipes into a shell, and what another program pipes, which waits), _isolated 6,
# _commands 5 more (a file on a program's input read as its script; what printed into a shell), check_self_grant 3 more
# (its deadline, its caches, the scripts the code binds), _lex 3 and _bare 3 more (quoted braces kept whole; env -S read
# as env's own words), SYNTHESIS_IMPORT 3, _simple 2, _code_of 2, READER_WRITES 2, check 1, _spells 1, _spellings 1, and
# one line each for _CALL, UNREAD_INPUT, SHIELD, OUTPUTS, GIT_RUNS, GIT_FIRST, ABSOLUTE and the operator list, less
# _script_file's 4 (it opens its file through _regular). approvals.py 6: transcript reads the path the prompt hook recorded
# (and only one that is there), remember records it. hook.py 1: the prompt hook records it.
# The coordinator's ruling on the plugin's own scripts (2026-11-14): core 3 more and plugin 3. guards.py 3: _shipped 1
# more (only the release the guard runs from, or a script and the modules beside it that it imports byte for byte that
# release's copy, in place of the synthesis home and a plugin cache's guard match), _protected_roots 1 (the runtime's
# releases, current and bin), and a script file outside the release that imports synthesis's code waits apart from the
# approval-call refusal 1.
# What the 30-day replay of recorded commands showed the round-1 code misread (2026-11-14): core 5 more and plugin 5.
# guards.py 5: _lex 5 (arithmetic, whose own substitutions alone run, and an array's values, kept in its word; the
# substitution branch and the `$` branch step past `$((` in place); _dquote's arithmetic, the empty word no longer read
# as a reader's writing option and the import check for synthesis's code each change one line in place.
# The coordinator's ruling on Python without -I (2026-11-14): core 18 more and plugin 18. guards.py 18: _stand_in 11 with
# its two blank lines (a module a program imports or runs with -m that a file where it starts could stand in for),
# PYTHON_ENV 3 with its blank line (the variables that move Python's module path, set on the line), _unread 1 (the -m
# exemptions under the same rule), and _self_grant 3 (why only isolation is missing, and a hold that says -I or a clean
# folder needs no code). And 1 more to both: the refusal of a program that imports synthesis's code and that its reader
# cannot follow says that, not that it runs the approval code (its words take a second line).
# The coordinator's ruling on Python script files (2026-11-14, after the 30-day replay held about 3,700 such runs a month
# for want of a full proof): core 138 more and plugin 138. guards.py 138: _python_files 47 (the script and each module
# of its own it imports, read whole: a file or package in the folder Python looks in first named like no module found
# elsewhere, or one a package names relative to itself, and theirs in turn, with the packages that hold a module run
# with -m; a file there named like a module found elsewhere stands in; past TEXT_LIMIT, OWN_MODULES or the call's time
# it waits), _shows 30 in place of _proven's 22 (judged by what the text shows: no write or run the reader recognizes,
# or each placed outside the protected folders, a module of its own by any write it holds; once a call, under the
# cap), _imports 18 (each import a program's syntax holds), _module_file 16 (the file `python -m` runs when the folder
# it starts from holds it; one found elsewhere keeps the full rule), _found_elsewhere 9, _python_writes 15 (a member
# read inside its own reading, where the reader recursed without end, leaves the writes it reaches unplaced and no
# member followed after it, a file argparse opens to write is a write, and the call's deadline it stops at), _self_grant 10 (each script read with its
# own modules, the import check for synthesis's code over all of them, the text check in place of the proof), _unread 2
# (a module run with -m from the folder that holds it), the block's comment and blank lines 13, and TEXT_LIMIT with
# OWN_MODULES 1 in place of PROOF_LIMIT 1; df on the readers' list, _code_of reading to TEXT_LIMIT and the call's
# module cache change lines in place.
# The coordinator's ruling on programs that use synthesis's own code (2026-11-14: waiting on every import stopped every
# probe, review script and skill script outside the runtime that reads through it): core 119 more and plugin 119.
# guards.py 119: _synthesis_reach 78 (what a program does with synthesis's code: names one of its writers under any
# name it is imported by, reaches it in a way the reader cannot follow, or reaches a protected folder through its own
# paths, each such call spelled out as the folder it returns), _synthesis_own 14 (whether a module makes a name itself
# or only imports it), SYNTHESIS_WRITES 13 (synthesis's writers, which a test reads from the source), _self_grant 5 (the
# check over a script and its own modules and over Python on the line, and where its paths lead counted as named),
# SYNTHESIS_PLACES 2, _shows 2 (a program read with its paths spelled out, and a write where they lead unspelled taken
# to land there), SYNTHESIS_DEFS 1 and 4 blank lines.
# What the replay of that rule showed it misread (2026-11-14): core 17 more and plugin 17. guards.py 17:
# _synthesis_reach 10 (a module printed or shown as text is no module handed on; a call inside an f-string, or one
# whose place cannot be read with certainty or whose spelled-out text does not parse, is not spelled out), _ancestors 7
# with its 2 blank lines (the nodes that hold a node), less _synthesis_own's 2 (only a name a module imports leads
# elsewhere, so a value it makes by a tuple, a dunder or a name it no longer has does not).
# 5.22.1 merged into the batch (2026-11-15): the ceilings are 5.22.1's (core 15,840, plugin 41,083) with the batch's four
# paragraphs above summed onto them (529 each). In check_outgoing, 5.22.1's 3 lines that ask a code for every window
# request of a line become the batch's loop over every sends command, which gathers each waiting code (a window, a
# batch or a command it cannot read) and returns them together: `waiting` 1 and its return 2, in place of those 3. And 1
# more to both: SYNTHESIS_WRITES names the batch's writers (open_batch, batch_spend, close_batches and batch_refusal in
# sends, _batch in the CLI), as 5.22.1's test of that list reads them from the source, on a line of their own.
# 5.23.0, the Messenger surface and a chat saved from its page (2026-11-14): plugin 602 more, the core as it was.
# messenger_messages.py 274 (synthesis-daily-rituals): parse 56 (rows to chats, the owed and nudged ones, unread marks
# and the coverage line; a wall, another inbox's grid, an empty list without --empty and --end off the list's bottom
# refused), main 50 (plan, extractor and parse, and the text report), the docstring and imports 41, entry 32 (one row's
# lines; its age dated the latest it allows, its words checked against it), the extractor 27 (the named grid's rows,
# the address, dialogs and whether the list is at its bottom, as JSON; it only reads), plan 26 (the declaration, each
# inbox's way in and its day from the watermark), loaded 12, address 6, stop 5 and the constants 19, each with the
# blank lines after it. chat_page.py 273 (synthesis-message-exports): read_chat 54 (walls, the chat's address, name
# and zone, each message from its two labels; notices, messages without text and labels that disagree counted, not
# written), place 42 (the transcript holding the chat's page reads, else its messages with the same people, else
# --into, else a new name), the docstring and imports 37, save 36 (pairing with an export's blocks, the write and the
# coverage line), main 24, instant 18 (the minute in UTC, the hour the clocks went back, a time never shown), the
# extractor 17, loaded 13, label_of 9, people 6, Refused 4 and the patterns 13. import_messages.py 54: page_blocks,
# sender_of, pairs and read_from_page 37 (a block read from the page pairs with a message of its digest inside its
# minute, and draws a conversation only with the same people), plan 9 (both downloads find a transcript holding their
# page-read messages, each such message counts as present, and its docstring 2), the page mark and the minute 5, and
# message_block 3 (the page line). sync_watermark.py 1: messenger joins the stores that move only with their reader's
# coverage, and its help line wraps.
# 5.23.0, after the Messenger extractors' first live reads (2026-11-14): plugin 9 more. messenger_messages.py 1: the
# extractor looks for the list's scroll containers from its first row up, inside the grid or around it, and says the
# list is at its end only when it finds one and each is at its end. chat_page.py 8: read_chat 6 (the encryption notice,
# known by its sender and words before any time is read, and a label dated before 2004-02-04 held for a person),
# EARLIEST 1 and the held count in the coverage line 1.
# 5.23.0, review round 1 of the Messenger surface (2026-11-14, 21 findings): plugin 221 more, the core 3 of them.
# guards.py 3: MOVES 1 (a location assignment, assign, replace or window.open held on a messaging site), SCRIPT_ACTS 1
# (now on two lines to take it) and its comment 1. messenger_messages.py 66: read_time 22 (the read's own clock and zone,
# --read-at held to within five minutes of it), parse 21 (the --since moment, the reach from the last row in the list's
# order, rows above newer ones, pop-ups, the empty-list words, dialogs by their heading, no watermark without --since),
# the docstring and imports 10, shown 5 (names and previews on one line, separators shown), the extractor 4 (its clock,
# zone, pop-ups and dialog headings), entry 2 (`You` only in the page's forms, each row's span), CLOCK_SLACK 1, UNTRUSTED
# 1 and plan 1 (each inbox's own watermark), less main 1. linkedin_messages.py 17: reach_of 7 (an entry's latest moment),
# parse 7 (moments, and no watermark without --since), the docstring and import 4 and plan 1, less main 2.
# sync_watermark.py 18: since_moment 15 (the first moment a --since names; a day that is no day refused) and _store_reach
# 3 (a coverage moves only the inbox it names). chat_page.py 42: read_chat 13 (the labeled notice only, held items, reads
# joined only where they share two messages, twins), save 12 (pairing with what is held, the day reached only from before
# it, the held and passed-over lines), label_of 6 (the sender by the name the log gives), the docstring 5, HELD 5, paged
# 5, place 4 (evidence about the chat) and the extractor 2, less people 6, EARLIEST 2, LABELS 1 and FIELDS 1.
# import_messages.py 75: block_text 16, transcript_text 13, loose 11, page_holds 11 (evidence about the chat), plan 7 (a
# conversation split with a page read imported, partial pairs held, a page read's header kept), mine 6, text_digest 6,
# exact_blocks 6, main 5 (the held and split lines), holders 5, near 4 and page_blocks 2, less read_from_page 9 and
# read_transcript 8.
# Spelling across words (the coordinator, 2026-11-15: a skill script's path in the plugin cache and a project page's
# path were read together as naming the transcripts): core 43 more and plugin 43. guards.py 43: _statements 18 (a
# program's text cut into its statements, outside quotes and brackets, comments left out), _joined 18 (the parts one
# statement spells: from its code and pieces of a path, with at most one path written whole, and such a path alone
# only where they stand one after another), LITERAL 1, 6 blank lines; _spells judging each text and each word apart
# and expanding a word's variables, and the naming line handing it each word apart, change lines in place.
# 5.23.0 merged into the batch (2026-11-15): the ceilings are 5.23.0's (core 15,886, plugin 41,958) with the batch's
# 530 summed onto them (its four paragraphs and the writers' line); the two merged with no line changed.
# The batch's review round 2 (2026-11-15, 11 findings, #6 a sandbox's to close): core 119 more, plugin 122. guards.py 77:
# _checked_box 15 more (the newest call that could type is the check; back to the tab's last load, no page script but
# the shipped read-only ones; marks and inline read; when it was checked), _typed_elsewhere 21 (another session's record,
# where its prompt hook put it, showing a call that could type since the check), _read_only_scripts 20 (the composer
# check and 5.23.0's extractors, read from their scripts as their commands print them), _types 7 and TYPERS 3 (any
# browser or computer-use call, a shell's osascript keystrokes and their kin), PAGE_READERS 1, CHECK_SECONDS 2 fewer and
# its note 1 longer (15 seconds), check_desktop 3 more (a time's code binds the checked conversation and words, a check
# made after it releases it, the hold says so), check_outgoing 5 more (the session messages_send.py names is the one
# running it), FETCHES 1 more (photos and the fields that carry files), SYNTHESIS_PLACES 1 and _synthesis_reach 1 more
# (the batch's and the window's state files lead into the state, never spelled out). sends.py 42: _when 10 (a record
# line's time), _conversation_of 9 (a connector entry's conversation by the recipient fields it names), INVISIBLE 2 with
# its note 3 and 2 blank lines, _escaped 2 more (every invisible or variation character as its code), COMPOSER_CHECK 4
# more with its note 2 (the composer's mode, images in the box), _backed 6 more (the hold that named this digest with the
# code, and the code typed after it), _entry_problem 2 more (the sender's own tools are no connector entry); read_batch,
# batch_refusal, describe_batch and batch_spend change lines in place (the path, name and project escaped; the session
# the guard is told). messages_send.py 3 (plugin): main 2 (--session) and _send 1 (the session given to the guard).
# Reply mode read live (2026-11-15): core 3 more, plugin 3. sends.py 3: COMPOSER_CHECK 1 longer (its marks read every
# other child of the composer's parent, where the reply banner sits, and count a heading and a `Cancel reply` named by
# its text) and its note 2 longer.
# A plain composer read live (2026-11-15): core 1 more, plugin 1. sends.py 1: COMPOSER_CHECK's note 1 longer (a heading
# inside the composer counts only by its words, since the composer always holds a hidden `Compose` heading); the check
# changes in place.
# The batch's review round 3 (2026-11-15, 9 findings, #8 fixed on main): core 69 more, plugin 67. sends.py 48: the
# Messenger send step (#1, #2, #3, #6) 3 net: _READ 15 (the composer read the check and the send share, staged and
# marks across the composer's parent), _SHA 11 with its note 1 (SHA-256 in one synchronous run), SEND_MARK and
# SEND_SCRIPT 10 with their note 4 (read, compare and click in one run), send_script 7, batch_refusal 2 more (the step
# in the hold); COMPOSER_CHECK 11 fewer (built on _READ), composer 21, browser_entry 5 and _when 10 gone (the
# check-then-Return path). The sender's ticket (#5) 30: its note 3, TICKET_SECONDS 1, _ticket_file 4, sender_ticket 5 and
# ticket 15, with their blank lines. The code tied to the guard's own request (#4) 10: _requests_file 4, batch_refusal 3
# more (it records the request), _backed 3 more (it reads that record, never the session's). What a listing prints
# (#7, #9) 5: _controls and checked 1 more each (a lone surrogate refused), _escaped 1 more (only what draws a glyph
# prints as it is), _entry_problem 2 more (a tool name holds only letters, digits and _ . : -). guards.py 10: the send
# step 7 net (_send_step 35 with its own urllib import, _batch_send 32, _refused_scripts 25, _listed_on_messenger 16,
# _messenger_site 5, STEP_KEYS 3, MOVES 1 more for open( by any name; _checked_box 58, _typed_elsewhere 21, _types 7, TYPERS 3
# and CHECK_SECONDS 1 gone, check_desktop 20 fewer); the sender's ticket 2 (check 4 more: it files the ticket for a
# command it lets run; _judged_send 2 more: the sender's tools take it; check_outgoing 4 fewer: the --session check
# gone); the requests ledger 1 (the coarse places). cli.py 11: the `script` action 10 and --entry 1. messages_send.py 2
# fewer (plugin): --session gone.
# Round 3's probes on that head (#2: an opener script on a tab no list of tabs had named yet passed): core 8 more,
# plugin 8. guards.py 8: _refused_scripts 8 more (a page no list of tabs names takes no page script 4, the page a
# javascript: address runs on 3, its note 1).
# The send step runs only on a tab this session made (the coordinator's ruling on the opener, 2026-11-15): core 63
# more, plugin 63. guards.py 63: _made_here 43 (the tab's id from this session's own tabs_create result; since then any
# page script but the shipped ones in its record or its sub-agents', and any action on it, or naming no tab, in another
# session's record, void it), _send_template 12 (the shipped send script, for some conversation and digest, opens no
# window) and _when 8 (a record line's time), each with its blank lines; _send_step changes in place.
# 5.23.0, round 3 of the batch review, finding 8, and that fix's own review round 1 (2026-11-15: words typed into a
# Messenger box with the browser tool, then Return pressed through osascript, and the Playwright plugin's browser tools,
# sent with no code; the review found 15 more ways through and 16 false holds): core 611 more and plugin 611. guards.py
# 609. Keys, clicks and other apps from the shell, 409: _acts_outside 77 (a command read through the scripts, programs,
# runners, task recipes and shell files it runs, a program the shell names, a file the line writes), _osa_code 73 (an
# AppleScript or JavaScript script with comments and strings out: a member a string names written as it runs, a
# template's code kept, a pattern passed over, `¬` and `|name|` read, a string never closed found), _program_acts 54 (an
# input library or module it uses, or a command it starts, from its calls, command spans and strings, an AppleScript kept
# in a variable of a program that runs osascript), _osa_judge 36 (the apps a script names and the verbs it uses, System
# Events by its UI verbs, words the shell fills in), _osa_source 25 (its -e lines, its file with $HOME filled in, its
# input, or the line's heredocs), _recipe 17 (a make target's recipe or a package script), _acts_in_line 18 (every
# reading of the line's variables, the line as its caller parsed it, a line the parser cannot read), osa_send 8,
# _code_only 5, _app_name 4, _unquoted 4, _home 2, the tables and patterns 51 (ACTORS, INPUT_PROGRAMS, INPUT_WORDS,
# HS_ACTS, the three descriptions, UI_SCRIPTING, ACTING_APPS, SENDING_APPS, OSA_KEYS, SE_VERBS, OSA_OTHER, OSA_UNREAD,
# OSA_CALLED, OBJC_SAFE, AUTOMATION_URL, TERMINALS, INPUT_LIBS, INPUT_MODULES, IMPORTED, SPAWNS, QUOTED_RUN, CALLED_WITH,
# LOOKS_OSA, PROGRAM_STRINGS), the comment 9 and 26 blank lines. Browser tools from any server, 173: _driven_steps 39
# (a tool's steps as a browser batch reads them, on its page: a click by the control the current page's snapshot names for
# its target or ref with the agent's words, a line-break key, a dialog, dropped text, an unknown tool as a step that may
# send), _line_events 25 (a call or a result from a Claude Code record or a Codex rollout), driven_tool 16 (Playwright's
# names, any other server's by its words), check_driven 14 (run_code from a file or starting a command, the code bound to
# the call), _driver_events 13, _driver_page 13 (the page its results or its own last navigate show), _driver_ref 9,
# _caller 6, DRIVERS, DRIVEN, READ_WORDS, UNKNOWN_PAGE, PAGE_LINE and PAGE_MARKS 13, the comment 7 and 18 blank lines.
# Elsewhere 27: check_outgoing 9 (the line's keys and apps, and a hold that says what they do), _bare 7 (`script` and
# `launchctl asuser` run the command they are given), _program 5 (node's --eval and -p, perl's -E, php's -r, deno eval
# and run), the dispatch 4 (a driven tool is read before the connectors), DRIVES and PRESSES_ENTER 3 (a browser server's
# own code acts through its page and keyboard), _web_app 2 (a page nothing shows), less _browser_call 3 (its search moved
# to _caller). sends.py 2: command_send reads an osascript by the guard's reading of its script, across its lines, in
# place of the one-line pattern. A reuse of the reader of a Python program's writes to spell the commands it starts was
# tried and dropped: over two days of records it took 168 ms a program on average and 4 s at worst.
# Main's key and browser-tool fix (e783606f) merged into the batch (2026-11-15): the ceilings are main's (core 16,497,
# plugin 42,569) with the batch's 793 and 794 since 5.23.0 summed onto them (the paragraphs above from "5.23.0 merged
# into the batch"); the two merged with no line changed (MOVES keeps the batch's open( by any name beside main's DRIVES
# and PRESSES_ENTER; check_outgoing keeps the batch's reading of every sends command and main's skip of a key or app).
# The message guard's skill move (binding rule 18, the principal's ruling of 2026-11-15) moves prose only: no code line.
# 5.23.1: core and plugin each 10 more, all in guards.py: _real 7 (where a path leads, asked once a call: the recorded
# heredoc shape asked 11,746 times over 102 paths and took 1.11 s on CI's macOS runner under Apple's Python 3.9, 0.31 s
# on this Mac; with it, 123 times and 0.105 s) and its 3 blank lines. The per-call reset and the 29 places that ask
# change in place.
# 5.24.0, releases from the protected runtime with no code (the principal's decision packet of 2026-11-15, row
# "releases"), as review round 1 left it: core 280 more and plugin 400. guards.py 147: _release_tool 47 (the release
# launcher install wrote, for an interpreter it would still pin, by its absolute path, plain words alone, each
# documented option once with --repo-root or --install-only --tag, a named session only the asking one, the line
# unwrapped exactly from Codex's shell tool, on that checkout), release_checkout 30 (the canonical checkout: a
# checkout's root, an origin, every remote's fetch and push address as git uses it the repository on GitHub, on main,
# its own and a worktree's config keys from those that run nothing; unreadable is a reason), _kit_loaded 20 (the release
# tool's modules a program loads, found by file where Python finds them, or found nowhere while it names a protected
# folder), the block's comment 9 with its blank lines, the constants 15 (RELEASE_REPOSITORY, RELEASE_KIT, GITHUB_REMOTE
# and PLAIN_LINE 1 each, RELEASE_OPTIONS 2, RELEASE_CONFIG 4, KIT_FILES 2, KIT_LOADS 3 with its blank lines),
# _canonical_remote 5 and _kit_file 5 with their blank lines, _shipped 5 (the release kit is never the plugin's own, in
# any spelling), _self_grant 5 (a program loading the kit waits), check_self_grant 4 (the exact launcher line passes,
# never one a program starts, never with a pending code) and check 2 (a Codex command judged in its workdir).
# install.py 123: interpreter_problems 18, pinned_python 15, launcher_text 11, pinned 10 and launcher 6, each with its
# blank lines (the interpreter pinned at install: its own real path, owned by root with every folder above it, writable
# by neither this user nor its groups, Python 3.9 or later; each launcher runs it with -I -S under env -i with only the
# named variables, the system's folders first on PATH, and refuses when there is none); the launchers' comment 8 and
# constants 25 (KEPT 7, ENTRY 6, GIT_KEPT 4, PYTHONS 3, NO_PYTHON 3, SAFE_PATH 1, ENTRY_POINTS 1) and the runtime's
# kit line 1; _pinned_run 11 with COMPILED 4 and COMPILE 4 in place of the in-process _compiled 8 and _compile 7 (the
# runtime compiled for the pinned interpreter, beside its source, where an isolated run looks); install 13 (nothing
# older than the running release installs; the staged copy must hold the listing before current moves; its
# docstring); takes 8, _differences 8, _blob 5 and Refused 4 with their blank lines; _owned_files 1 and the shlex
# import 1; less the three fixed launcher texts 13 and the 2 lines of the git hook's old text. doctor.py 10:
# check_hook_script 10 (every launcher is the text install writes for the interpreter it pins, which must still be one
# install would pin). release.py 120: fresh_clone 19, github_state 12, floor_problems 12, install_preflight 11,
# runtime_listing 10, remove_clone 6, clean_env 6 and on_main 4, each with its blank lines (a fresh clone of what
# GitHub serves, made with git's own config left out in the protected releases folder, and everything built, pushed,
# exported and installed from it; GitHub's main tip and tag read the same way; nothing older than the running runtime
# or GitHub's latest release; an install's tag on main in the clone; the runtime's listing; only a clone it made is
# removed); main 16 (--tag and the rules for it and --repo-root, the clone, the version it holds, the runtime from it
# with its listing, the clone removed, the doctor after every install); the docstring 15 (the launcher commands, the
# fresh clone, the stages renumbered); preflight 4 (GitHub's state and the floor); CANONICAL_URL, TAG and GIT's
# comment 3 and the CANONICAL comment 2. PLUGIN for REPO, ci_state, git, collections_head and publish's read-back
# change lines in place.
# 5.24.0, a session start never replaces an installed runtime from its harness's folder (the principal's sandbox
# rulings of 2026-11-15; review round 1's open item 1): core 29 more and plugin 29. hook.py 20: _newer_plugin_note 18
# with its blank lines (once per version: both versions and the release launcher's install line), _emit 1 (a system
# message beside the context) and session_start 1. doctor.py 6: check_package's warning for a newer plugin 5 and its
# fail message's second line 1. install.py 2: install's docstring (first_only, the first install only, in place of
# forward_only). cli.py 1: `install --first`, which the bootstrap passes.
# 5.24.0, review round 2 of releases from the protected runtime: core 42 more and plugin 63. install.py 39:
# refresh_launchers 18 with its blank lines (every launcher that differs from what the runtime writes rewritten, for the
# interpreter it pins, re-pinned when that one may no longer run the guard: N4), pinned_git 10 with its blank lines and
# GITS 2 with its comment 3 (git by its real path, checked as the interpreter is, never Apple's /usr/bin shim, which finds
# its git through a cache in this user's own temporary folder), launcher_text 4 (its own home whatever the caller
# exports, N2, the real git's folder first on PATH, its docstring) and install 2 (a release's install of a folder with
# no runtime raises, N8). hook.py 3: every session start puts the launchers right, with or without a plugin folder.
# guards.py: a workdir, a terminal tab's cwd, env -C and git -C placed by their real paths (N1) and refresh_launchers
# among the writers change lines in place. release.py 15: _running 10 with its blank lines and fresh_clone 1 (a run
# removes only its own clone and those of runs that ended, N8), floor_problems 2 (GitHub's highest version tag read by
# git with its own config left out, never by a gh on PATH, N7, and its docstring) and preflight 2 (its docstring: the
# commit it read is the one returned and released, N10). build_collections.py 6: tree 5 (each collection file's id held
# to its bytes in memory, N3) and the hashlib import 1. Then plugin 6 more, all in release.py: main 5 (a run from an
# installed runtime refuses a synthesis home other than the one that runtime is installed in, N2, whatever launched it)
# and STALE_CLONE 1 (another run's clone is removed only when that run is gone and the clone is hours old, N8);
# build_collections.py's tree, now written from memory with fast-import, its index in the repository's own git folder
# and the tree held to the files' ids (N3), changes lines in place.
# 5.24.0, review round 3 of releases from the protected runtime: core 81 more and plugin 81. guards.py 30:
# check_self_grant 8 (a line whose cd lands elsewhere physically is judged again with every cd placed by its real path,
# M1), _commands 3 (each cd's textual and real places, and the mark that they differ), _CD_REAL 1 with its comment 4,
# _gated_push 9 (in a gated repository a push that creates, moves or deletes a version tag, or carries tags with
# --tags, --follow-tags or push.followTags, M5) and check_pr_gate 5 (its hold names the version tag); SYNTHESIS_WRITES
# names install's _install_lock and _install_locked in place. install.py 51: _install_lock 27 with its decorator and
# blank lines (one install at a time in a home, from its floor check to the switch of current, M2; its file one this
# user may only write, made so if an earlier build left it readable, since flock takes a file opened only to read and
# the guard lets a program that only reads run with no code; the file closed whatever happens), _older 7 with its blank
# lines (why a plugin may not replace the running runtime), install and
# _install_locked 9 (the floor read again under the lock just before current moves, the rollback parameter only the
# code-approved route passes, an install that stops when nothing can be pinned, M3, and the docstring), uninstall 4
# (install's own lock removed, and passed over in the sweep of releases), pinned_python 2 (Apple's /usr/bin shim refused,
# and its docstring) and the contextlib and fcntl imports 2. release.py: a clone folder named by the run's pid and a
# random part (M4) changes lines in place.
# 5.24.0, review round 4 of releases from the protected runtime: core 204 more and plugin 204, all in guards.py.
# _commands and _walk 64 (101 lines become 42 and 123: a line is read from every starting point its changes of folder
# give it, each kept on a list with the folder, the one before it, pushd's stack, the subshells open, what was piped,
# whether a command before may have changed a folder and the folders the reading found there or missing; a cd that may
# fail has its own folder read on at the end of its && chain, a cd piped into a command or a list sent to the
# background moves nothing past its subshell, the last of a pipeline both ways; the physical reading runs inside the
# parse, so a nested check no longer resets it; `env cd` moves nothing; auto_cd and a command named by a substitution;
# a cd in eval, source or a trap leaves the line unplaced; and the docstring; Q1), _landings 28 (each landing of a cd or
# pushd: OLDPWD, CDPATH and cdpath entries, cdable_vars values, zsh's `cd old new`), _cd_sources 33 (what the line sets
# up for those, read with its quoting taken away, and what leaves it unplaced: a CDPATH it cannot read, a redefined cd,
# a function or alias on a line that changes folder, BASH_ENV, ZDOTDIR), _moved 9 (the folder stack after a landing,
# out of the old cd branch), _unquoted_line 7 ($'…', backslashes and quotes taken away), _keeps 5, FOLDER_KEEPERS 3 and
# _enterable 3 (whether a cd may fail: no folder there now, or a command before that may make, remove or move one),
# PLACINGS, FOLDER_MOVE, UNQUOTED, FUNCTION and ESCAPES 5; _gated_push 22, _remote_tags 12 and check_pr_gate 1 (a push
# waits only when it makes, moves or deletes a version tag the remote is asked about, a branch named v... is a branch;
# Q3); check_self_grant 5 fewer and _CD_REAL with its comment 5 fewer (the physical pass and its flags gone, the
# unplaced wait added); the blank lines between the new functions 22. _simple hands on the operator after each command
# in place. install.py: the rollback keyword gone (Q4), and CDPATH and OLDPWD kept by the launchers, in place.
# Then core and plugin each 64 more, all in approvals.py, so a grant is read before it is spent and finding the
# principal's prompt reads only the approval window (a Codex record of 1.9 GB took 4.6 s to read from its start, past the
# hook's 4 s, after the grants had been deleted): _lines_back 16 (a record's lines from its end), _spend 13 (a grant taken
# once, the bytes it held returned), _stamps 10 (every time a line carries), typed 9 more (read from the end; a run of
# lines older than the window ends it), consume 6 more (read, check, then spend; a grant changed during the check is
# never used), STAMP and the run's two constants 2, and the new functions' 8 blank lines.
# Then each 46 more, from that fix's review round 1 (a compaction block of older lines after the prompt ended the search
# before it; a long line was read in time proportional to its length squared; a deadline later in the same call lost a
# grant spent earlier): approvals.py 42 (give_back 13 and SPENT 1, with 4 blank lines: a call that is held gives back the
# grants it used; _lines_back 9 more, a long line kept as its pieces and read back only to a position; grant_from_prompt
# 5 more, the record's size when he typed; typed 3 more, read back to that position; consume 3 more, what it used noted;
# _stamps 2 more, a number read by its length; MARGIN 1; backed 1 more), hook.py 4 (pre_tool_use: the list cleared, and
# the grants given back when the call is held).
# Then each 101 more, from that fix's review round 2 (a deploy, a send, a send window's count and a voided grant stayed
# recorded when a later check of the same call held it, so the retry was refused; a grant given back could be found half
# written; a prompt line longer than the margin was cut): the hook is now the boundary, writing a call's records only
# when it lets the call through. guards.py 45: settle 10 (each record written if the call is let through, undone in
# reverse if it is held, the grants kept spent or given back), _after 4 and _void 4 (a record queued; a grant voided at
# once and put back if the call is held), EFFECTS and UNDER_HOOK 2, with 8 blank lines; check 15 more (its body moved to
# _check, the records settled here for a direct caller, also when the check raises); _record_deploys 6 with 2 blank lines
# (the deploy brake's record, written at settle), less check_deploy 3 and check_outgoing 3 (their records queued in
# place). approvals.py 33: put_back 21 with 2 blank lines (a grant written beside its place and linked in, so it appears
# whole or not at all; a write that takes only part), less give_back 7 (it calls put_back); void 7 more (it returns what
# it removed); _lines_back 10 more (the line holding the read's first byte read whole). sends.py 17: undo 8 with 2 blank
# lines (a window's send counted at once and undone if its call is held), log 4 more (an id per send, its mark
# returned), ledger 3 more (an undone send left out). hook.py 6: BEGAN 1 with its blank line (the deadline counts from
# the process's start), pre_tool_use 4 more (the guard's records settled when it answers; an answer later than a harness
# waits keeps them).
# Then each 49 more, from review round 3 (a sender that runs check_send itself left no record of an approved send; a
# record that could not be written ended the hook with no answer, so Claude Code ran a held call; two window sends counted
# at once lost a planned send when the second was held; an agent's program could call the guard's new writers):
# guards.py 30: _entry 23 with 2 blank lines (the first check a caller enters starts the call's records and settles them
# unless the hook answers; check, check_send, check_deploy, check_desktop, check_driven and check_outgoing are entries,
# their 6 decorator lines), _DEPTH 1, settle 6 more (each record its own, the first failure raised after the rest),
# check_desktop 1 more (the window decision under the send lock), the guard's writers in SYNTHESIS_WRITES 1, less check
# 10 (its wrapper is _entry). sends.py 16: _note 7 and _rows 3, with 4 blank lines (a line about a send, "undone" or
# "settled"; a day's lines), settle 4 more and spent 3 more (the window closes once its last planned send has gone, so
# one still being judged keeps it open), less undo 4 and ledger 1. hook.py 3: pre_tool_use 3 more (a record that cannot
# be written holds the call, and the answer still goes out).
# Then each 51 more, from review round 4 (two threads would share a call's records; an interrupt left the hook's flag
# on; a call held because its record failed kept its grants spent and the records before it; the send lock taken inside
# itself waited for ever): guards.py 34: _record_deploys 10 more (the deploy record put back as it was if a later record
# fails), _logged 6 with 2 blank lines (a send's line, undone the same way), _entry 8 more (one thread judges at a time;
# the first entered puts the depth back however it ends), _JUDGING 1 and `import _thread` 1, settle 6 more (a call whose
# record fails is held: every record undone and its grants given back). approvals.py 15: alone 12 more (taken again
# inside itself in one process, it does not lock again), _ALONE 1 with 2 blank lines. hook.py 2: pre_tool_use 2 more
# (the hook's flag put back however the check ended).
# Then each 37 more, from review round 5 and CI on b458c09f (refusing a second thread broke two identical calls at once,
# which the send lock serializes; the hook settled another thread's records; the send lock's count was the process's; an
# interrupt just after the guard was taken left it taken; putting back a deploy record erased another call's; an alarm
# as the deadline was taken down escaped the hook with no answer): guards.py 32: answered 7 and hook_answers 3, with 4
# blank lines (the hook settles only the call its own check judged, in the thread it answers for), _PENDING 1, _swap 6
# with 2 blank lines (a file replaced whole), _entry 4 more (a second thread waits its turn; the lock taken and freed
# inside the try; the hook's call's records kept for its answer), settle 4 more (the records given, or the current
# check's), _record_deploys 1 more (a deploy recorded meanwhile stays). hook.py 10: pre_tool_use 3 more (an alarm as the
# deadline is taken down still holds; an interrupt settles as held), _answer 5 with 2 blank lines. approvals.py 5 fewer:
# alone 2 more (the thread that holds the lock) and `import _thread` 1, less give_back 6 and its 2 blank lines (settle
# puts back the grants it is given).
# Then each 21 more, all in guards.py, from review round 6 (a commit that entered the guard while it settled waited for
# ever; the alarm in a check's own finally left the hook's call unsettled; a thread inside the send lock entering a check
# could wait on a thread waiting for the lock): answered 9 more (a check cut short in its own finally: what it left is
# settled and the guard freed), _entry 8 more (no entry while this thread settles or holds the send lock; the hook's
# call marked as entered; the depth and the lock put back last), hook_answers 3 more (records an unanswered call left
# stand), _SETTLING 1.
# Then each 5 more, all in guards.py: answered 5 more, from review round 7 (an interrupt after the check handed its
# records over and before it freed the guard left the lock taken): the guard freed whichever records the check left, and
# no check entered while the answer settles them.
# 5.24.0, the runtime changes only on the principal's code (review round 2 of 5.23.1, N5 and N6; his sandbox rulings
# of 2026-11-15): core 156 more and plugin 156, measured. guards.py 120: check_runtime 26 (the hold, bound to the command,
# the folder it runs in and each folder's runtime hash; the line read as written too where it uses a variable it does
# not set; with its blank lines), _cli_words 24 (the CLI's words by every spelling: its name, a link, -m, its module or
# install.py by path, a shell, a runner), _runtime_change 25 (what it does to the runtime, said for the principal; a
# folder it cannot read bound as such), _cli_reads 20 (the CLI's own parser reads the words; a word the guard cannot
# read waits), _named_cli 7, the section's comment 4, RUNNERS and CLI_MODULES 4, SYNTHESIS_IMPORT 1 (an import wherever
# a statement may start) and SYNTHESIS_LOADED 2 (a name or a file of synthesis's handed to a loader), _synthesis_reach 6
# (such a file, loaded 2; one only opened runs only by exec or eval 2, so a syntax check passes; the runtime named for
# what an installer writes 2) and the dispatch 1. install.py 22: traces and TRACES 10
# (what a runtime leaves in a home), install 8 (first_only: kept where the runtime is whole, refused loudly where it is
# not), the module's docstring 2 and uninstall's last report line 2. cli.py 14: parsed 13 and command_at 6 (one reading
# of the CLI's words for it and for the guard), less _main's 6, and `install --first` 1. hook.py and doctor.py change
# lines in place.
# 22.18's review round 1 (H1, H2) and 5.23.1's round 4 (Q4): install and uninstall themselves spend the principal's
# code for the install that happens: core 160 more and plugin 165, measured. install.py 116: approval 17 (spends the code,
# or files the request and says what the hook says; the session's own record where no hook ran), _stage 16 (the copy
# made in the protected releases folder, from which the install is made), _read 14 (a regular file's bytes, opened
# without waiting), _files 12 (every file an install copies), release_route 12 (the release tool from the protected
# runtime, started isolated), change 10 (an install's subject and words, a rollback named as a downgrade), package_digest
# 10 (sha256 of each file by its path and length), subject 9, uninstall 8 (it spends the code itself), install 5 (the
# check on the staged copy, the release route, the day-end copies from the installed release), Unapproved 4,
# RELEASE_TOOL 3 and the stat import 1, less package_hash's 5. approvals.py 19: answered (the code as the session's record
# shows it, where no prompt hook made a grant). cli.py 16: _shell 8 (the session a shell belongs to), cmd_install 5 and
# cmd_uninstall 3 (through install and uninstall, a refusal said). guards.py 9: _cli_words 7 (the CLI's own folder; a
# bare `synthesis` PATH finds elsewhere is no CLI) and _runtime_change 4 (the install's own subject), less check_runtime's
# 2 (it checks the grant and spends nothing). setup.py 1 and release.py 4: a refused install is said, not raised.
# Merged with main at b8efb5ee (5.23.1's approval fix, 2026-11-15): main's ceilings (core 16881, plugin 42953) and this
# branch's two itemized raises above (core 156 and 160, plugin 156 and 165): core 17197 and plugin 43274, measured.
# 22.18's review round 2 (K1, K2): core 1 more and plugin 10, measured. install.py 1: release_route's docstring says it
# trusts the process's main program until 22.8's launcher brings a grant the hook issues. setup.py 9: `--session` 2,
# main 5 (a shell acts only as its own session; the session handed to the install and the uninstall), install_runtime's
# docstring 2; install_runtime's and _uninstall's own lines change in place.
# Releases from the runtime (22.8) merged with 22.18 at 71198117, which carries main at b8efb5ee: 22.18's ceilings (core
# 17198, plugin 43284) and 22.8's itemized raises above from main at 82412084 (16507 and 42579 there: core 636, plugin
# 783), less 4 each that the merge's own lines save, measured: install.py 4 fewer (the floor's `_older` gone, as 22.18's
# rollback kind is the floor; `traces` reads a releases folder holding only the release tool's clone, a staged copy or
# install's lock as no release; install's docstring and its locked half joined), guards.py 1 more (the writers list),
# cli.py 1 fewer (the install call joined).
# 22.18's review round 2, K1, as 22.8 closes it (the coordinator's direction of 2026-11-15): core 57 more and plugin 57.
# install.py 41: _spend_release 28 (the hook's grant spent once, for the release tool's fresh clone in the protected
# releases folder at the tag `v<version>`, its staged copy holding exactly that tag's tree), grant_release 9 (what the
# hook writes for the launcher's line), _grant_file 3 and RELEASE_GRANT_SECONDS 1, the check and the grant bound when
# the module loads 1 with its comment 4 (a function put in `install.approval` changes nothing), install's docstring 1,
# and the blank lines 6, less release_route 11 and RELEASE_TOOL 1 (no main program or interpreter flag trusted).
# guards.py 16: _grant_release 12 (the version of the tag the line names or its checkout's manifests carry; a dry run
# granted nothing), check_self_grant 2 (the grant written where the launcher's line passes) and blank lines 2;
# _release_tool hands on the options it read in place of a yes.
# The judge (M38, plan item 21.3; the principal's rulings of 2026-11-14) adds 428 to the core and 709 to the plugin: a
# model that reads each reply the shortcut list flags before it goes back, after 44 of 54 replies revised after a
# shortcut sendback were found at least 85% the same with only the phrase gone, and blind labels of 70 recorded list
# hits found 7 real shortcuts. judge.py 367: the docstring 14; the imports and their blank lines 19; the constants 31
# (the policies' folder, the rule for content that addresses the judge, the two addresses, the deadline with its limit
# and the cloud's least time, the cap and the cache, log and token limits, the loopback names, the config's keys, the
# verdict's fields and the quote marks 10; the pattern for content that addresses the judge, with its comment, 8; the
# instruction to the model 13); _second 34 (the cloud's second opinion: its key and the time left, the month's cap
# reserved at its most before the request and settled from the answer's usage, the notice once a month); settings 33
# (every key checked, so a section that cannot be used is said); _post 23 (a request given up at its deadline whatever
# the server does, never through a proxy on loopback); _judged 23 (the cache, the local verdict, the second opinion
# only where it is unsure, content that addresses the judge held, and nothing asked once no time is left); ask 19
# (never raises; logs each verdict asked for; the caller's limit beside the config's deadline); _verdict 18 (one object
# of exactly five fields, a rule the policy names on the side it decides, a span that is in the content); _ask_local 16
# (the first installed model answers, at temperature 0 and in the verdict's schema, its token counts logged); _log 12
# (fixed words, counts and digests, kept to about 4 MB); Policy 11 with its digest; Verdict 10; parse_policy 10;
# _spend 9; _url 8 (loopback for the local judge, https for the cloud); _locked 6; _recall 6; _remember 6 (the newest
# 2,000 verdicts); _prompt 5 (the block whose markers carry the content's digest); ConfigError, load_policy, _sha,
# _plain and _folder 2 each; and 44 blank lines between them. reply_check.py 61: shortcut_problem 26 (only a reply the
# list flags is asked about; a sure pass clears the hit, a pass the judge is not sure of clears nothing, a hold is sent
# back with what it read, the list decides when no judge answers, a section that cannot be used is said),
# shortcut_verdict 16 (a hit the first reading clears is asked a second, narrow question, and cleared only when both
# pass surely; a second question with no answer clears nothing), _judged 9 (fenced code set aside, a long reply cut to
# the paragraphs that hold a hit and its last three), FENCED, JUDGED and ROOM 3 (the judge's room inside the Stop hook),
# WHERE and SECOND 1, blank lines 8, and 2 fewer in check(), which now runs the shortcut check last so the
# judge's time never pushes the hook past its limit. install.py 0: the runtime's hash covers the judge's policies, in
# the line that hashed its modules. The plugin's 281 more are judge_replay.py, the replay each model and policy runs on
# recorded list hits before it ships: the shebang and docstring 26; imports, the runtime's path and its one line when
# the runtime is missing 21; the hook's two marks 2; _text 4; the three harnesses' readers 62 (Claude Code's 29,
# each entry once across records; Codex's 15; Muse's 17; their table 1); turn_ends 14; split 8 (each label's larger half
# to dev, with the seed); labeled 15 (each labeled list hit found by its record's path and line, judged only while its
# digest matches); _ollama 5; percentile 3; main 71 (the records and their turn ends, the list hits, each model's
# verdicts asked as the hook asks them, the first reading alone, latency, the cleared items' file, the unload); report
# 22 (the matrix by label for each half, the first question alone, and the gate); the entry point 2; and 26 blank
# lines between them.
# Giving that judge the principal's last message adds 37 to the core and 53 to the plugin (2026-11-15: the three test-half
# shortcuts both candidates cleared were asks the principal's earlier words had settled). reply_check.py 27: last_message
# 25 with its two blank lines (the newest user entry in a Claude Code record that no harness marked as not the
# principal's, what a harness wrapped into it left out). guards.py 1: the judge's writers, with the reply check's two new ones in its own
# entry, in the set of the runtime's writers a script that names one is held for (a test from 5.23.0 reads it from the source). judge.py 9: ASKED 1 (its last 3,000 characters), the instruction's
# sentence on it 1, _prompt 1 (a block of its own, with a code of its own), _judged 1, ask 5 (passed through to both
# questions, cut from its end, its length and digest logged). judge_replay.py 8: the principal's words with each Claude Code
# prompt and their import 2, turn_ends 2 (each turn end's last message), main 1 (the first question timed alone) and
# report 3 (both configurations' gates and latencies), and judged 8 (the models' loop in a function of its own, so the
# deadline a run raises to count slow verdicts is put back for the next run in the same process).
# The cloud judge (the principal's ruling of 2026-11-15: measure a cloud model as the judge on the labels, and ship it only
# if it passes the gate) adds 79 to the core and 119 to the plugin. judge.py 71: _cloud 39 in place of _second's 34 (the
# cloud model as the judge, or a second opinion: the key of the reply's workspace, the month's cap reserved and settled,
# adaptive thinking and the verdict's strict schema, a refusal or an unfinished answer no verdict, its tokens logged),
# notice 17 (the cap's word to the principal once a month, with or without a verdict), _key 15 (the key read from the
# keys file at call time for the workspace, the default for the rest, none for a workspace mapped to null, the file
# never quoted), _judged 8 (the cloud model alone as the judge), _tls 7 (the system's certificate bundle where the
# interpreter has none), _schema 5 (the verdict's shape held to both judges), settings 5 (a judge of either kind or
# both; the keys file and each workspace's path), SYSTEM_CA_FILES 1, _post 1, ask 1, the ssl import 1, blank lines 8,
# less 2 in _ask_local and 1 in Verdict (its notice field gone). reply_check.py 8: workspace_of 5 and its two blank lines
# (a folder's workspace under ~/workspaces, read past links), shortcut_problem 1 (the workspace and the cap's notice
# passed through). judge_replay.py 40: judged 15 (cloud models with each item's workspace key, an item whose workspace
# has none left out and counted, tokens and dollars from the judge's own log), record_workspace 13 and its two blank
# lines (the workspace a record ran in), main 9 (the cloud model's arguments and each record's workspace), report 1 (the
# gate's limit, and no pass where nothing answered).
# The judge on the harness's own plan (the principal, 2026-11-15: synthesis must not depend on people buying API credits;
# the cloud stays an option) adds 107 to the core and 127 to the plugin. judge.py 93: _subscription 42, primary 8 and
# _first 3 with their six blank lines (Claude Code's print mode or Codex's exec on the person's plan, with no tools,
# every hook off, no user settings, plugins or memory and no session kept, in a room of the judge's own with its marker
# set, stopped at the deadline, a refusal, an error or an answer that is not a verdict no verdict; which judge reads a
# reply first: local, else the plan of the reply's harness where its workspace is not left out, else the cloud),
# settings 9 (an entry per harness with its model, command and effort, and the workspaces left out), _judged 10 (the
# plan's judge first, none for a harness without one, the cloud's second opinion after either), ANSWER and BY_TOOL with
# their comment 4 (the verdict through Claude Code's structured-output tool as the model's first act: an answer written
# as text first cost two to three seconds more), NOT_THE_PLAN with its comment 4 (the credentials that outrank the plan's sign-in kept out of the judge's run: in
# print mode an API key in the environment is used before the plan, which would bill past the cloud's cap), HARNESSES,
# ENTRY_KEYS and MARKER 2, the docstring 2, the subprocess
# import 1, notice 1 (which judge decides alone past the cap), ask 1. reply_check.py 12: shortcut_verdict 11 (where the
# judge is a service both questions are asked at once, so a flagged reply waits about one answer's time),
# shortcut_problem 1 (the reply's harness passed through). hook.py 2: inside the judge's own run the session-start,
# prompt and Stop hooks return at once, so a verdict is never judged, and the guard still guards. guards.py 0:
# _subscription among the judge's writers, in its line. judge_replay.py 20: the usage 1 (the plan's, the cloud's and the left-out options, the cloud's missing until now), main 4 (the plan's model, its harness and
# command, the workspaces left out), judged 15 (runs on the plan, items of a left-out workspace counted and left out,
# both questions timed at once as the hook asks them, the first question's own time from the judge's log).
# The doctor's look at the plan's judge (2026-11-15: the fall back to the word list is never silent) adds 108 to the
# core and 109 to the plugin. doctor.py 76: check_plan_judge 27 (a line for each harness whose plan judges replies: ok
# where its model answers inside the judge's deadline, saying it timed an invented sentence and a flagged reply takes
# longer, else a warn with the fix; a judge section that cannot be used one warn), plan_status 18 (the sign-in read from the command line's own status command, asked as the judge's run asks: a
# plan, an API account, none, no command, or unknown), _plan_fix 16 (each failure's fix in plain words), PLAN_NAMES 1,
# the section's heading 1, run_checks 4 (the probe in the background beside the other checks, only where a judge is
# configured, and its lines or why it could not tell), and nine blank lines. judge.py 32: probe 12 (one invented
# sentence the way a flagged reply goes, nothing logged or kept), _why 7 (a failed run's cause in fixed words: a flag the
# command line does not know, no sign-in it could use, a model the plan does not offer, else a refusal; the judge's log
# names it too), plan_env 4 (the run's environment less the credentials that outrank the plan, shared by the judge and
# the doctor), _subscription 2 (a command that is not there named so), PROBE and PROBE_SECONDS 1, and six blank lines.
# judge_replay.py 1: every item judged on the plan --harness names, whichever harness recorded it (all 33 personal
# items were recorded in Claude Code, and Codex's plan was measured on them).
# Merging main at 5.23.1 into the judge branch sums both sides' growth from their common base (core 15,886, plugin
# 41,958): the judge branch's 759 core and 1,117 plugin, itemized above, and main's 995 and 995, itemized above.
# The Stop hook's time for the plan's judge (the principal's approval, 2026-11-15: a flagged reply's two questions took
# up to 7.2 s at the 95th on his plan) adds 5 to the core and the plugin, all in doctor.py: check_plan_judge 4 (below
# the judge's ceiling the fix for a slow plan judge is the config's deadline, at the ceiling a faster model, and a probe
# whose flagged reply would take longer than the deadline warns too), FLAGGED 1 (a flagged reply's time against the
# probe's sentence, measured). judge.py, reply_check.py, hooks/hooks.json and Muse's manifest 0: the judge's ceiling and
# the reply check's room at 8 s and the Stop hook at 10 s in every harness, each in its own line.
# Review round 1 of the judge (2026-11-15, H1 and H2: a written setting made the Stop hook run any program and post to
# any host) adds 40 to the core and 39 to the plugin. judge.py 28: _program 13 with its two blank lines (a `command` is
# used only where it resolves to the file the harness's own name does on PATH or in its install locations, else nothing
# runs), _url 6 (the cloud's address only its provider's own host over https, on port 443, with no user in it),
# _subscription 3 (the harness's own program or no run), PROVIDER_HOSTS, NAME and LEVEL 2 (a model is a plain name and
# an effort letters: values on the command line, never options), settings 1 (each key path ends in the provider's
# name), the shutil import 1. paths.py 21: INSTALLS with its comment 7 and expand_install 10, with their blank lines,
# moved from doctor.py so the judge and the doctor share the harnesses' own install locations. doctor.py less 9: the 15
# lines moved out for 1 that names them, its glob import gone, and check_plan_judge 6 more (a `command` that is not the
# harness's own program is named in a warn, and its status command and probe never run). judge_replay.py less 1:
# --cloud-url, which the binding leaves nothing to choose.
# 5.24.0, the judge (21.3, from main at b8efb5ee) merged into releases from the runtime (22.8, which carries 22.18 and
# main at b8efb5ee): main's ceilings (core 16881, plugin 42953), 22.8's itemized raises above from main (core 1006,
# plugin 1167) and 21.3's (core 804, plugin 1161), and 1 more each that the merge's own line adds, measured: core 18692
# and plugin 45282. install.py 1: SYNTHESIS_JUDGE_RUN in the launchers' kept variables (they run the hook under env -i
# with only the variables the runtime reads, so without it a turn hook inside the judge's own run would judge again).
# 21.3's line in package_hash gives way to 22.8's package_digest, which hashes every file of the runtime package, the
# judge's policies among them; 21.3's install.py 0 stays 0.
# 5.24.0 on Apple's Python 3.9, the floor CI holds: core 2 more and plugin 2, measured. install.py 2: `from __future__
# import annotations` with its blank line, so the `dict | None` annotations 22.18 gave approval, install and uninstall
# are not evaluated as the module loads (under 3.9 importing install.py raised TypeError, and so did doctor.py's import
# of it; 22.8's branch had no pull request, so CI's 3.9 job never ran on it).
# The combined review of 22.8 with 22.18, round 1 (C2, C8, C10, C7a): core 52 more and plugin 79. guards.py 45:
# _system_shell 20 (the shell a wrapped launcher line names: by its path, or the first of its name on the harness's own
# PATH with no folder before it a user could write, C2), _sealed 13 (owned by root with every folder above it, writable by
# no user: the interpreter pin's test for a file or a folder), _grant_release 6 (the manifest read with _regular, C7a),
# _release_tool 2 (the wrapper's shell checked) and blank lines 4. install.py 7: _spend_release 4 (the remote's tag
# named as the clone's HEAD, its tracked tree clean, C8), RELEASE_URL 1, and `from __future__ import annotations` 1 with
# its blank line 1 (C10). release.py 27: clone_problems 10 and held_to 5 (the clone held to the verified commit after each
# harness command), install_and_verify 3 (the check after each harness), main 5 (the listing read before any harness
# command runs, the checks after gh and before the install) and blank lines 4.
# C2 completed in the same round: core 4 more and plugin 4. guards.py 4: _sealed 5 (the path held as named as well as
# resolved, so a link of a user's on the way does not count while the system's own do, and a path with `.` or `..` in
# it is none), _system_shell 1 fewer (its docstring 1 more, naming the open race; the 2 lines that refused any PATH with
# a folder a user writes ahead of the system's shell gone, since that refused Codex's shell tool wherever such folders
# come first, A7).
# 5.24.0, 22.8's new head (cd4d906c: round 1 of the combined review, then C2 completed) merged into release/next at
# 95b875c3: release/next's ceilings (core 18694, plugin 45284) and 22.8's two raises itemized just above (core 52 and 4,
# plugin 79 and 4), less 2 each: 22.8's install.py 7 counts `from __future__ import annotations` and its blank line
# (C10), the same two lines the Python 3.9 paragraph above counts, and the merge holds them once. Measured: core 18748
# and plugin 45365.
# 5.24.0, round 4 of the batch approval's review, findings 1 (its plain form) and 3, both on 5.23.0 (2026-11-15: the
# navigate tool alone was never judged and a `javascript:` address was read as written; on a messaging site's page a
# script clicked Send by a name built as it ran): core 101 more and plugin 101, all in guards.py: _refused_scripts 20 (on a
# messaging site's page, or a page a driven browser's record does not show, only the shipped readers' scripts run; a
# javascript: address is such a script), _tabs 20 (each browser's own newest list: the pane's `tab-N` ids, its own
# tabs_context and its navigate's result), _read_only_scripts 17 (the extractors as their commands print them, read from
# the release), _script_address 6 and _url_read 5 (an address as a URL parser reads it, and the code a javascript: one
# runs), _browser_item 4 (a javascript: navigate is a script step), check_desktop 3, _steps 2 (a navigate read as a
# parser reads it; a javascript: one runs on the page it is on), _driven_steps 2 (a driven browser's javascript:
# navigate), _puts 1, BROWSER_STEPS 1 (the navigate tool), desktop_tool 1, PAGE_READERS 1, the comments 8 (the rule and
# the 60 days it was decided by; the pane's ids) and 10 blank lines.
# Main's 5.23.1 page-script fix merged into the batch (2026-11-15): core 59 more and plugin 59 on the batch's own ceilings.
# Of main's 101, its _refused_scripts, _read_only_scripts, PAGE_READERS and their comment fold into the batch's own (the
# batch's _refused_scripts 7 more: every other messaging site's page, and a page a driven browser's record does not show,
# takes only the shipped readers, and a javascript: address is named as one; its comment 5 more, with the 60 days the rule was decided by). What stays of main's:
# _tabs 20, _script_address 6, _url_read 5, _browser_item 4, _steps 2, _driven_steps 2, _puts 1, BROWSER_STEPS 1,
# desktop_tool 1, TAB_LINE's comment 1 and 4 blank lines.
# Review round 4 of the batch approval (2026-11-15): core 109 more and plugin 113. guards.py 66: _sender_runs 15 (the
# messages sender's run a command makes, its program resolved as the write rules resolve one: its real file, arguments
# and folder), _moves 10 (a step that may leave its tab on a page no list shows yet), _refused_scripts 12 (a script after
# such a step, another session's newer list unless an earlier step went to an address), _made_here 7 (only this browser's calls that name the tab or none and can
# change the page, none a hook refused, and the extension's own `Created new tab` words), _messenger_site 4 (every host
# the guard counts as Messenger's), _listed_on_messenger 4 (the newest list across sessions decides), _tab_list and _tabs
# 2 (a list's time), check_send 1, QUIET_ACTIONS 1, _batch_send 1 (where its script's report will be), check 1 and 8
# blank lines. sends.py 41: _reported 13 (whether a Messenger send's script sent, from its report), _run_key 7, ledger 4,
# ticket 2, sender_ticket 1 (a ticket bound to a run, one for each run, taken by that run alone), _escaped 2 and
# BLANK_NAMES 1 (a blank by its name), open_batch 1 (closed 12 hours after its code was typed), log 1, the comments 3 and
# 6 blank lines. cli.py 2: `sends log` names a send its script declined, or one not yet confirmed. In the plugin,
# messages_send.py 4 more: it hands the guard its own run (its file, the arguments it was run with, its folder).
# Main's guard path cache (82412084, its 5.23.1 note above) merged into the batch (2026-11-15): core and plugin 10 more,
# _real 7 and its 3 blank lines, as on main; the batch's per-call reset names it beside the sender runs.
# The coordinator's ruling on round 4's measurement (2026-11-15): on a messaging site's page a script the guard cannot
# read is refused, one that acts waits, a read passes, in place of refusing every script but the plugin's own: core 30
# more and plugin 30, all in guards.py. _unread_script 7 (a call by a name built as it runs, code in a string the page
# runs, text never closed), _script_acts 5 (the acts rule over the code too, and its new spellings), _refused_scripts 2
# (a javascript: address refused there whatever it runs), UNREAD_SCRIPT 2, SCRIPT_ACTS_MORE 2, PAGE_CODE 1, the comment
# 5 and 6 blank lines.
# Main's rule merged into the batch (2026-11-15): core and plugin 32 more. Main's 30 less its _refused_scripts 2, which the
# batch's own takes in 1 line: every other messaging site's page takes main's rule, and a javascript: address there is
# refused whatever it runs; the batch's Messenger rule (only the plugin's own scripts) stays as built.
# And 3 for round 4's #9 in the batch's own words: a page a driven browser's record does not show takes no script but the
# plugin's own, since main's rule there no longer refuses every script.
# Review round 1 of that rule (2026-11-15): core 60 more and plugin 60, all in guards.py. _writes_by_fetch 15 (a fetch,
# Request or XHR writes unless its method is a literal GET or HEAD, in any spelling), _unread_script 8 (the form named in
# fixed words; code only where it reaches a sink), _script_code 7 (an optional call read as a call, X.call( as a call of
# a dotted X), _record 6 (a sub-agent's own record), UNREAD_FORMS 4, _script_acts 4 (PAGE_ACTS for a page's script; a
# GET by XHR reads), CODE_SINKS 3, SCRIPT_ACTS_MORE 3 (optional, bare and destructured calls; other parts of the
# address), _steps 3 (a page no list shows is unknown; the pane's first page), PAGE_ACTS 2, _driver_events 2 (a call a
# hook refused left out), _refused_scripts 1, HANDLERS 1, SERVER_CODE 1, _osa_code 1 (`/` after `++` or `--` divides),
# _driver_page 1 (a javascript: navigate is no page), _driven_steps 1 and 6 blank lines; less PAGE_CODE 1,
# UNREAD_SCRIPT 2 and 6 lines of comment.
# Review round 1 of main's rule merged into the batch (2026-11-15): core and plugin 66 more. Main's 60, less its
# _refused_scripts 1 (the batch keeps its own), plus 6 lines of comment main took from a block the batch never carried
# (the new block's comment lands whole), and 1 for the batch's refusal on a page no list shows, now named for every
# browser (a tab not listed yet, a sub-agent's, a driven browser's after a tab change).
# The batch's moved rule, before its round 5 (2026-11-15: a pane batch on localhost that clicked and then read was
# refused, ordinary work): core and plugin 11 more, all in guards.py. _refused_scripts 6 (a move is strict onto or from a
# Messenger site's page or one no list shows, else ordinary, where a read runs and only what acts or
# cannot be read waits for its own call; a navigate to an address places the page anew), _local 3 (a local app's host,
# where a click, a key or a typed line break moves nothing) and its 2 blank lines; _moves keeps its line count.
# Review round 2 of main's rule merged into the batch (2026-11-15): core 69 more and plugin 69, all in guards.py, as on
# main. _writes_by_fetch 37 (method and body read in the init of fetch or Request alone, or in the object a variable
# given there holds and what is set on it; an init the reader cannot follow is a write), _tab_list 9 (preview_start's
# answer places the pane; one that names no address changes no page), check_desktop 9 (a call that sends only if a page
# no result shows is a messaging site's is told to read the page first, with no code asked, in a browser whose reads show
# its page), _defined_names 8 (a name the script defines is no page's send), SHOWS_PAGE 1, BARE_SENDS 1, _script_code 1
# (`[].x.call(` is a call of x), _script_acts 1 and 2 blank lines; the batch's MOVES and its message on a page no list
# shows keep their line counts.
# Review round 3 of main's rule merged into the batch (2026-11-15): core and plugin 71 more, all in guards.py, as on
# main less what the batch had: _shared_tabs 26, _writes_by_fetch 14, _listed 12, _script_acts 6, _defined_names 4,
# MEMBER_SENDS 2, _LISTS 1 and 6 blank lines; the batch's _when and its _tab_list with the list's time stand.
# Review round 5 of the batch (2026-11-15): core and plugin 56 more. sends.py 50: _table 10 (the system's process table,
# one `ps`), _harness 8 (the hook's harness: its nearest ancestor that is no shell, interpreter or the hook's launcher),
# _own_line 7 (a process's command line as the system shows it), _ancestors 6, ticket 3 (taken only by a process of
# that harness whose command line is the run's), sender_ticket 1, NOT_HARNESS 1, the comment 4 and 10 blank lines (#4).
# guards.py 6: _refused_scripts 6 (a Messenger page's own rule named after a move; every kind of move in the refusal),
# _moves 3 (a page script that acts, a form value, an upload; `exact` the guard's own word), _steps 1, _sender_runs 1
# (the line its process shows), less _local 3 and its 2 blank lines (a local app's page moves too) (#1, #3).
# Review round 2 of that rule (2026-11-15): core 69 more and plugin 69, all in guards.py. _writes_by_fetch 37 (method
# and body read in the init of fetch or Request alone, or in the object a variable given there holds and what is set
# on it; an init the reader cannot follow is a write), _tabs 9 (preview_start's answer places the pane; one that names
# no address changes no page), check_desktop 9 (a call that sends only if a page no result shows is a messaging site's
# is told to read the page first, with no code asked, in a browser whose reads show its page), _defined_names 8 (a name
# the script defines is no page's send), SHOWS_PAGE 1, BARE_SENDS 1, _script_code 1 (`[].x.call(` is a call of x),
# _script_acts 1 and 2 blank lines.
# Review round 3 of that rule (2026-11-15): core 83 more and plugin 83, all in guards.py. _shared_tabs 26 (Claude in
# Chrome's tab at the newest list that names it across the session's record and its sub-agents'), _writes_by_fetch 14
# (an init the reader cannot follow is read by a method or a body anywhere in the script, so a read through a fetch
# wrapper passes; keyed by a name built as it runs, it waits), _listed 12 (each record's newest list, read once per
# version of the file), _when 6 (a list's line's time), _script_acts 6 (a call by a method the script defines, on `this`
# or an object it defines, is no page's send), _defined_names 4 (an object's or a class's method, a property or a field
# given a function), MEMBER_SENDS 2, _tab_list 8 less _tabs 6 (the list's time, split as on the batch), _LISTS 1 and 10
# blank lines.
# Review round 4 of that rule (2026-11-15): core 22 more and plugin 22, all in guards.py. _bracketed 8 (a balanced group,
# for the init reader and the IIFE rule), _writes_by_fetch 5 (U1: an init not followed is read by a method or a body in
# what the script passes to a call, not in what a callback returns or names), _shared_tabs 4 (a sub-agent record whose
# last 8 MB name no tab list is not parsed: a busy session's 70 records), _script_acts 3 (U4: the object an IIFE of the
# script's own returns) and 2 blank lines.
# Merged with main's 5.23.1 (2026-11-15): main's ceilings above, plus this branch's notes since: core 101, 30, 60,
# 69, 83 and 22 more, plugin the same (the path note's 10 was main's already).
# Review round 5 of the page rule (2026-11-15): core and plugin 5 more, all in guards.py: _writes_by_fetch 5 (W4: an init
# the reader cannot follow is read by a method named anywhere in the script again, as before round 4).
# Review round 6 of the page rule (2026-11-15): core and plugin 5 more, all in guards.py: _writes_by_fetch 5 (a method
# read only as an object key, a shorthand by its const's one literal, or a member assignment: a parameter or a property
# read named method held a read through a wrapper).
# Review round 7 of the page rule (2026-11-15): core and plugin 1 more, in guards.py: ASSIGN 1 (every assignment
# operator, for each assignment the rule reads: Y3's `o.method ??= 'POST'` passed as a read).
# 5.24.0, 22.12 (fd332225: the messaging-site page rule, from main at b8efb5ee) merged into release/next at 56302819:
# release/next's ceilings (core 18748, plugin 45365) and 22.12's raises itemized just above (101, 30, 60, 69, 83, 22, 5,
# 5 and 1, core and plugin alike: 376 each), measured: core 19124 and plugin 45741. 22.12 named its release 5.23.2; its
# first paragraph's label is 5.24.0, the release that carries it.
# Then each 122 more, for Codex code mode (board request 22.33, 2026-11-15). guards.py 57: code_mode_script 13 and
# _recorded_script 15, each with 2 blank lines (a code-mode script passed on purpose and never read as a shell line;
# under `command` only by Codex's record of that very call), CODE_MODE_SIGN 2 with its 4-line note and 2 blank lines,
# _mcp_name 4 with 2 blank lines and _line_events 6 more (the calls a script makes, read from Codex's item_completed
# events under the name its hook gives them), _check 4 more (the script passed; a bare string read as the command) and
# shell_command 1 more (an `exec` call that is no script read from `input` or `code`). doctor.py 65:
# check_codex_nested_hooks 34 and _nested_proof 21, each with 2 blank lines, and its bounds 1 and refusal pattern 1 with
# a 2-line note and 2 blank lines (the proof, from Codex's own rollouts, that hooks still run on nested calls; records
# that cannot be listed warn).
# Then each 37 more, all in sessions.py, for the session index of code-mode work (22.33's follow-up): _Session.nested 19
# and _tag 12, each with 1 blank line (the files a script's nested patches and commands wrote, read from Codex's
# item_completed events; the tagging moved out of wrote), _codex 5 more (a script's call marked; the events read),
# __init__ 1 more (this reading's call and script ids), wrote 2 fewer (its loop moved into _tag; a script never read).
# Then each 16 more, from review round 1 of 22.33. doctor.py 14: _lstat 5 with 2 blank lines and _nested_proof 5 more (only
# a regular file is read, opened without blocking or following a link, its first line within a bound), NESTED_FIRST 1 and
# check_codex_nested_hooks 1 more (each listed file's lstat). guards.py 2: CODE_MODE_SIGN's note 2 more (what each helper
# does, by Codex's own description of the tool).
# 5.24.0, 22.33 (3ec6c350: Codex code mode, from main at b8efb5ee) merged into release/next at 877fbabf: release/next's
# ceilings (core 19124, plugin 45741) and 22.33's raises itemized just above (122, 37 and 16, core and plugin alike: 175
# each), measured: core 19299 and plugin 45916.
# Round 2 of the combined review, R2-1: core 3 more and plugin 3. install.py 3: _spend_release's docstring 2 (the tag
# asked of the release URL from the root folder, so no config of the clone's sends the question elsewhere) and its git
# environment 1 (no GIT_DIR or GIT_COMMON_DIR naming a repository other than the one each call names).
# 5.24.0, 22.8's final head (42d21552: round 2 of the combined review, R2-1) merged into release/next at ad371ceb:
# release/next's ceilings (core 19299, plugin 45916) and R2-1's raise itemized just above (core 3, plugin 3), measured:
# core 19302 and plugin 45919.
# 5.24.0, problem A of the review of the runtime's carried scripts (2026-11-15: the meeting skill's client and a curl of
# the same JSON-RPC called the local workspace server's send_gmail_message with no code, since a write to this machine
# is no post to another host): core 248 more and plugin 248, all in guards.py. _tools_called 67 (the tools a program's
# text calls: a call_tool call, a JSON-RPC dict or JSON text, its name a literal, a loop over literals, a function's or
# a lambda's parameter followed to the calls that pass it, a name taken from its arguments, or unknown; its literal
# arguments; a module it imports counts only its literals; another language by the names its text gives), _mcp_calls 49
# (an HTTP client to an address here, a program inline, on its input, in a file or a module with the modules of its own,
# its arguments read for a name it takes from them, a shell file it runs), _http_body 41 (data words, @file, a file
# option, its input, cat substitutions, HTTPie's fields; what it cannot read), _check_mcp 35 (judged as the tool's own
# call, else one code for the exact command and the programs it runs, a call read twice judged once), _rpc_calls 16 (a
# request or a batch), _mcp_endpoint 10, _json_object 8, the section's note and patterns 15, and _connector 7 (the
# connector's judgement, which check and the shell route now share).
# 5.24.0, problems B and D of the same review: core 253 more and plugin 253, all in guards.py. B 94 (an agent's own Python
# read a script file and handed it to osascript's -e with no code while `osascript <file>` waited; pointed at the
# local-messaging transport, a Messages send): _osa_files 27 (each script file the program names, or takes from its
# arguments, judged as `osascript <file>` is; one it writes first, does not name or cannot be read waits; the plugin's own
# as shipped, and a run the principal approved in this call, judged by their own gates), _osa_cut 20 (how a list that
# shows no whole script is cut short: a computed script file, a computed -e script or input, a shown file with computed
# arguments, shown -e lines), _osa_from 13 (a computed script read from a file, in its expression or in what its name is
# given), _writes_script 13 (a write whose target spells a script file it hands osascript, or a name given one; a log or
# a record it writes is none), the note and patterns 9 (OSA_EXT, FILE_READS, WRITE_TARGET), _program_acts 9 (the cuts it
# keeps, osascript's words in an array of their own, a lookup of osascript is no run, a script file it writes, the
# program's file and words), _acts_outside 2 (the program's file and words) and check_self_grant 1 (the run the
# principal approved). A's reading 22 more, from replaying 60 days of recorded commands through it: _tools_called 21 (a
# literal list, a dict's keys, a loop that unpacks, an item's key, a method's own parameter, a JSON-RPC helper called
# with the method, and a program whose strings only name the method is no call) and MCP_LINE 1 (a program the guard
# cannot read is an unknown call only where its line names a local server). D 137 (`git status` ran the program a
# repository's own core.fsmonitor names, which wrote into the state folder): _git_programs 67 (the line's environment,
# git's options, GIT_CONFIG_COUNT and GIT_CONFIG_PARAMETERS, a file the line points git at, the repository found upward and
# its worktree's common folder, the last value read winning and a helper list emptied, each key's command line: a hooks
# folder's executables, a ! command, an alias run as git, a named credential helper; the environment's programs and the
# exec path; the boolean words), _git_config 26 (sections and subsections, continued lines, quotes, escapes, comments, and
# the files include and every includeIf name), check_git_programs 26 (each program judged by the whole shell guard where git
# runs it; a value it cannot read, and nesting past two levels, held for the protected-folder code), the note and patterns
# 17 (GIT_PROGRAMS, GIT_PROGRAM_ENV, GIT_DEPTH) and the dispatch 1.
# Then 13 more in each, all in guards.py, for the guard's own time on what those readings read (a program with 3,000 tool
# calls took 0.95 s, and a 200,000-character line 0.77 s in the write-target pattern; now 0.08 s and 5 ms): _tools_called
# 11 (each name's assignments, loops and parameters, each function's calls and each lambda's name, indexed once a program
# in place of a scan of every node for each name; past 64 calls, one more is unknown) and _writes_script 2 (a write
# method's receiver read back from its call, and the names given a script file found in one pass).
# Review round 1 of the send routes (2026-11-15: one line in ~/.gitconfig made every git read run the agent's program; a
# program posting a body it read from a file, curl to LOCALHOST, a scanner's git and a planted .git/hooks/pre-commit ran
# with no code): core 188 more and plugin 188, all in guards.py. Git's other scopes 54: _git_scopes 27 (the system file,
# the global and XDG files or the one GIT_CONFIG_GLOBAL names, with what they include, the repository's and its
# worktree's, and each submodule's for a command that reaches them), _hook_names 8, _git_programs 5 (each scope's programs
# apart, a helper or an SSH command only for a command that reaches a remote, hooks only for one that runs them,
# synthesis's own git-hooks folder never, the commit check's repository hooks for a commit) and the tables 14 (GIT_HOOKS,
# GIT_QUIET, GIT_NET, GIT_REMOTE_KEYS, GIT_ANY_HOOKS, SYSTEM_GITCONFIG; BOOLEAN_WORDS on one line). The scanners 52:
# _scanned_folders 33 (the context doctor's --project and --root; repo_state.py's repos.yaml paths and --discover),
# check_git_programs 16 (a repository a scanner reaches that names a program waits) and GIT_SCANNERS 3. A program's
# request body 29: _posted_bodies 20, _mcp_calls 4, MCP_POSTS, BODY_GIVEN and STDIN_READ 5. A planted hook 53:
# check_hook_writes 22, _hook_folder 12, _hooks_pointed 12, the section's note 6 and the dispatch 1. sends.py's LOCAL
# changes in place (any case, a trailing dot).
# Then 1 more in each, from the round's replay (a scanner reaching repositories under a hooks folder the user's config
# names waited 115 times): _git_programs 1 (a hooks folder's hooks take the scope of the setting that names it).
# Review round 2 (HTTPie's :8765 shorthand, curl's URL in a variable, http.client with host and port apart, stray_lessons.py,
# git config core.fsmonitor, a bare repository's pre-receive and -c include.path ran with no code): core 66 more and
# plugin 66, all in guards.py. HTTP forms 27: _curl_config 15 (a config file's url, data and request read as words, or
# unread), _mcp_calls 6 (the :port shorthand, a URL the shell fills in, input on a redirect), check_outgoing 4 (the
# line's readings with its variables filled in), BODY_GIVEN 1 and _posted_bodies 1 (host and port apart, a method or a
# body by position). Scanners and git config 12: _scanned_folders 7 (stray_lessons.py's --repo, pr_queue_scan.py's
# repos.yaml, sharing_scan.py's repository, portfolio_review.py's --index, the doctor's own knowledge roots),
# _hooks_pointed 4 (any key that names a program) and GIT_SCANNERS 1. Receiving and bare hooks 25: _receiving_hooks 18,
# RECEIVE_HOOKS 3, _hook_folder 3 (a git dir's own hooks folder) and _git_programs 1. Line includes 2 (_git_programs).
# Then 1 more in each, from the round's replay (the line's readings had made 26 programs unknown calls): check_outgoing 1
# (a reading counts only an HTTP client's call); a request's host and port count only side by side, and `.end()` no body.
# Review round 3 (node's fetch with a file body, node's http.request with the port in a constant, urlopen's data by
# position, a helper's reading call beside a file posted, HTTPie's --raw, `curl -d "$BODY"` and an include named by
# --config-env ran with no code; program posts were read spelling by spelling): core 435 more and plugin 435, all in
# guards.py. A Python program's bodies 183: _py_bodies 148 (each write it makes: a body keyword, a body by position for
# urlopen, Request, an opener's open, a library's post, put and patch and http.client's request after its method, send
# and sendall when it opens a connection by hand, a call handed a write method, a write method set where no write takes
# it, a .data it sets, a client it starts from a list or a shell line; each body read through literals it joins, a
# request it builds and that request's method, a file by a name it spells or takes from its arguments or argparse, its
# input, its own functions' returns, a parameter's every call and default, a name it changes in place; each expression
# read once, a cycle unknown), the reader's bindings 34 (_bindings 35 and _constant 9, which _tools_called now shares,
# dropping its own 10: `with` targets, unpacking, names changed in place, a method given by a name only that literal is
# given, byte literals), the patterns 5 (BODY_KEYS, WRITE_METHODS, SHELLED, LOGGED, CLIENT_LINE) less round 1's 4
# (MCP_POSTS, BODY_GIVEN, STDIN_READ). A node program's bodies 164: _js_read 44 and _js_kind 10 (a string, a join,
# JSON.stringify, a file read, a name and what changes it in place, an object literal's method and its tools/call's
# name), _js_bodies 33 (a body, data or json property, what .write(), .end() or .send() hands a request, a .post()'s
# body, a pipe into a request, a client it runs, a write method no write takes), _js_scan 16, _js_files 14, _js_called
# 10, _js_props 10, _js_parts 9, _js_pairs 7, _js_values 5, _js_expr 2, and JS_SITES, JS_RUNS and JS_FUNCS 4. The
# endpoint named together or apart 11 (_names_mcp 10, LOCAL_IN 1). _posted_bodies 16 (each body by its kind: a file,
# input, arguments, the lines a program starts; a program nested past what the readers follow waits). The line's
# variables 17 (_line_values 8, _filled 8 and _unfilled 5, less check_outgoing's 4: a body in a variable the line does
# not set waits, and one it sets is put into the words that use it whole). Includes by --config-env 3 (_git_programs).
# The section's note and the blank lines between its 18 new functions 41.
# Then 3 more in each, from the round's replay (the line's variables now reach a program's own path, so 15 client runs
# as "$C" with a JSON argument a substitution fills were read, and that argument counted as a possible tool name; and
# a program whose text names no endpoint is handed it by its line): _mcp_calls 2 (a word the shell fills in names a
# tool only when it can make a name; the line's port, path or arguments naming the endpoint) and _posted_bodies 1.
# Round 3's ruling (a program posting to an address an earlier command exported waits, as curl does): core 75 more and
# plugin 75, all in guards.py. A Python write's address 27 (_py_bodies: where a value comes from, each environment variable
# it reads or its arguments, through its names 11; a write's URL, host or base URL, or the connection it is made on 7; a
# line it hands a shell, with what it cannot read standing as a word the shell fills in 8; each such write's bodies 1).
# A node write's address 31 (_js_sources 11, _js_enclosing 10, _js_bodies 10: the call its options go to, their url,
# host or baseURL, the request a write or a pipe goes to). _posted_bodies 8 (those bodies judged when the address comes
# from a variable the line does not set, or an argument the shell fills in). curl's address only 4 (ADDRESSLESS 2 and
# _mcp_calls 2: a body, a header or an HTTPie field the shell fills in is no address). _line_values 1 (the environment a
# line gives a program, read with no $ in the line). The blank lines between the two new functions 4.
# Then 27 more in each, from the ruling's replay (a recorded line running a large program took over a minute, its body's
# values multiplying through its assignments; and a program's own helper called with a method and a body read as a
# library's request): _joinings 9 (a body joined from parts is each joining, while there are at most KINDS of them
# within TEXT_LIMIT), _py_bodies 6 (each name's sources read once, each body expression's kinds counted once, a function
# of the program's own read where it writes, not where it is called), KINDS 1, HTTP_HINT 3 (with no endpoint named, only
# a file that may make a request is read), _js_enclosing 3 (every site's brackets in one pass), _js_values 3 and
# _js_called less 1 (each name and each function read once), _js_bodies 2, _js_kind 1, _js_read less 2, and the blank
# lines around _joinings 2.
# Then 69 more in each, all in guards.py, from the ruling's suite on a fresh clone (five of the plugin's own scripts
# waited when run for their help or a dry run: os.open(path, flags) read as an opener's open(url, data), and a request
# to a host the Drive publisher spells, its query from the environment, read as an address the environment gives): _away
# 11 (whether an address's spelled start names a scheme and a host other than this machine, on a port that is not a
# local MCP server's, closed before anything filled in); _py_bodies 33 (the text an address spells before what it fills
# in, through a constant, an f-string, a + join, a .format() or a % 14; where an address comes from with none from one
# spelled for another host, through its names, lists and conditionals, each name read once 13; a connection's path names
# no host 1; the modules a program imports, whose own open() opens a file 1, and that rule's line 1; the blank lines
# between them 3); _js_start 16 and _js_targets 8 (the same for a node address, with the blank lines before each);
# curl's address rule 1 (an address spelled for another host, its path filled in, is that host's).
# Then each 5 more, all in guards.py, so the signature check reads the message and never its addressing (plan item
# 22.31: an email the principal had approved was refused because its recipient's address was at a persona domain):
# UNSIGNED 2 (the fields it never reads, at any depth: those that never render a link, the recipients and account, the
# sender, reply address, thread headers and subject, and an invitation's guests and calendar) and its comment 3.
# `_strings` taking the fields to leave out, and the check reading through it, change in place.
# 5.24.0, 22.17 (20255eb0: the local send routes, which carries main's 5.23.2 at 218da465) merged into release/next at
# c6c8e36a: release/next's ceilings (core 19302, plugin 45919), 22.17's raises itemized above (core 1379, plugin 1379
# over main at 218da465) and main's 5.23.2 raise just above (core 5, plugin 5), and 1 more each that the merge's own line
# adds, measured: core 20687 and plugin 47304. install.py 1: SYNTHESIS_WORKSPACES and WORKSPACE_MCP_PORT, which 22.17's
# send routes read, in the launchers' kept variables. 22.17's first two labels are 5.24.0, the release that carries them.
# Then core and plugin each 10 more, all in install.py: _stable_skill_files 4 (its docstring 2, and a carried skill's
# Python outside scripts/ beside its scripts/ folder, never its tests: the meeting fetcher lives in a folder of its own),
# STABLE_SKILL_SCRIPTS 4 (the meeting-transcripts, message-exports, local-messaging and context-lifecycle skills, whose
# scripts a seat's day-end runs from a plugin copy: of the plugin's 89 skill scripts, the installed guard held the four a
# day-end runs, since the runtime it compares a copy with did not carry them) and the comment that the installer and
# release kit is never carried 2.
# Then, that change's second version, core and plugin each 7 more. guards.py 6: _shipped 11 fewer (only the release the
# guard runs from: a plugin copy's bytes said nothing about the code it loads from other folders, its review's finding
# 1), _release 3 and _runtime_copy 8 with their 4 blank lines (the runtime's own copy of a script a plugin copy stands
# for), _self_grant 2 (a hold on such a copy names it). install.py 1: synthesis-bitbucket carried, whose pr_queue.py the
# rituals' pr_queue_scan.py loads from beside its own skill.
# Then core and plugin each 5 more, all in guards.py's _self_grant: what a script's line names, read apart from what its
# own text names (finding 2: a protected folder named as an argument let an unmodified copy write there with no code).
# The words after the script 1, the protected folder they, its input, the values the line gives variables, the folder
# it runs in or the files xargs hands it name 2, the hold names that folder 1, and the release's own script is told
# apart from the plugin's own (inside the release, its line naming none) 1.
# Then core and plugin each 38 more, all in guards.py: a script inside the release is the plugin's own only when it runs
# as the release holds it (finding 4: a module path set on the line was read and then ignored for a shipped script).
# _plainly 16 and its 2 blank lines (its interpreter's plain word with no path, wrapper, or option but Python's that
# take away what it loads, on a line that defines no function or alias, reads no file into the shell, exports nothing
# and gives no value to a variable in the environment or one that moves where a program loads from), PLAIN_OPTIONS,
# SETTERS, STARTUP and DEFINES 4 and their 2 blank lines, Run 6 and its 2 blank lines (the parser marks a command that
# an assignment or a wrapper stood in front of, which it otherwise reads past), _commands 1, and _self_grant 5 (the
# plain run, the values on the line that only say where the script lies, and a hold that says why the release's own
# copy waits).
# Then core and plugin each 1 more, in install.py: _stable_skill_files' docstring 1 (a carried skill's shell scripts
# outside scripts/, the meeting skill's server kit, which its doctor checks the service against, and its Python below
# scripts/: finding 6). Its test changes in place, and so does the fetcher's line naming the runtime's start.sh.
# Then core and plugin each 1 more, in guards.py's _self_grant: a module of a script's own that the same line writes
# is code the guard cannot read (finding 3: it was judged as it stood before the line rewrote it).
# Then that change's review round 2, core and plugin each 83 more, all in guards.py. The tables and helpers 58: _shared
# (a file that is also one in a protected folder, by a hard link: R2-4), _follows (the configuration file a release
# script follows, read as its line is: open-list item 1), _globbed (a pattern as the shell expands it: R2-3),
# MOVES_HOME and USES_HOME (a HOME the guard does not read, then used: R2-2), SERVICE_WRITERS (the kit's unit writers:
# R2-8), and SETTERS, STARTUP and DEFINES one line longer each where they grew (every builtin that gives a value, zsh's
# tied arrays, a parameter expansion that assigns), with their blank lines. check_file_write 10 (such a write waits for
# the principal's code), _plainly 4 (Python only with -s, -S or -I: R2-6; printf -v and print -v), check_self_grant 4,
# and _self_grant 7 (the config 1, the unit writers 3, a shell write to a hard link 2, a pattern expanded for the
# script it judges 1).
# Then its review round 3, core and plugin each 5 more, all in guards.py: SUBSCRIPTED 3 with its blank lines (a
# subscript assignment to an environment or startup variable, zsh's PATH[1,-1]=: N1) and _plainly 2 (asked in any case
# of the name). The interpreter check that round first added (N2, 30 lines) came out again when the ruling changed: it
# held ordinary work on Macs with Homebrew's Python first, so the interpreter's own folders are on the open list.
# 5.24.0, 22.15 (6e766635: the runtime's carried scripts, from main at 82412084) merged into release/next at 6e5057d5:
# release/next's ceilings (core 20687, plugin 47304), 22.15's raises in the eight paragraphs just above, from "Then core
# and plugin each 10 more, all in install.py" (10, 7, 5, 38, 1, 1, 83 and 5, core and plugin alike: 150 each), and 1
# more each that the merge's own lines add, measured: core 20838 and plugin 47455. install.py 2: takes 1 (a carried
# skill's files by the rule _stable_skill_files walks them with, so a release's staged copy and its tag's listing
# agree) and the carried list's comment 1 (the release tool rides along for the launcher, never the plugin's own).
# guards.py 1 fewer: one _shipped holds both rules, the release it runs from (22.15) and never its kit (22.8).
# Main's 5.23.1 and the page rule's round 4, merged into the batch (2026-11-15): the batch's ceilings above
# plus core and plugin 396: main's approval spend order (5.23.1, 374 beyond the path note the batch had; its notes
# above) and the page rule's round 4 (22: _bracketed 8, _writes_by_fetch 5, _shared_tabs 4, _script_acts 3, 2 blank
# lines). The batch's send paths keep their own records; main's decorator wraps the checks it wraps on main.
# Review round 6 of the batch (2026-11-15): core and plugin 22 more. guards.py 21: _navigates 8 (a page script moves a
# tab only when it can navigate; a location alias and Object.assign(location, ...) do), _local 3 again (a navigate or a
# click on a local app moves nothing, as ruled), NAVIGATES 2 and its comment 2, 6 blank lines; _moves keeps its count.
# sends.py 1: _own_line 1 (the system's /bin/ps with a clean environment); _table and _harness keep theirs.
# Review round 5 of the page rule, merged into the batch (2026-11-15): core and plugin 5 more, as on main:
# _writes_by_fetch 5 (W4: an init the reader cannot follow is read by a method named anywhere in the script again).
# Review round 7 of the batch (2026-11-15): core and plugin 29 more, all in sends.py. batch_unspend 9 (an entry given back
# when its call is held: an "undone" line and the spent mark taken back), _spends 8 (a spend an "undone" line names is
# none), batch_spend 5 (its mark, and its undo given to the guard's _after), _harness 3 (no harness under a process a
# terminal shares, or shells alone), SHARED 2 and 2 blank lines; guards.py's call sites keep their counts.
# Review round 6 of the page rule, merged into the batch (2026-11-15): core and plugin 5 more, as on main:
# _writes_by_fetch 5 (a method read only as an object key, a shorthand by its const's one literal, or a member
# assignment: a parameter or a property read named method held a read through a wrapper).
# Review round 7 of the page rule, merged into the batch (2026-11-15): core and plugin 1 more, as on main: ASSIGN 1
# (every assignment operator, for each assignment the rule reads: Y3's `o.method ??= 'POST'` passed as a read).
# 5.24.0, the batch approval (5f486d2f: one approval for a reviewed batch of sends, M37 part 4, with 22.12's fd332225,
# which release/next carries, and main's 5.23.1) merged into release/next at 9d80ab27: release/next's ceilings (core
# 20838, plugin 47455), the batch's raises over fd332225 (core 974, plugin 979) and 5 fewer each that the merge's own
# lines take away, measured: core 21807 and plugin 48429. The batch's 974 and 979 are its own paragraphs, from "M37 part
# 4" above to "Review round 7 of the batch" just above (410, 110, 7, 2, the writers' line 1, 119 and 122, 3, 1, 69 and
# 67, 8, 63, 109 and 113, 11, 56, 22 and 29: core 1020, plugin 1025), less 46 each of main's 5.23.1 and 22.12's lines
# that its own code folds in (main's 101 as 59, its rule's 30 as 32, round 1's 60 as 66, round 3's 83 as 71); its
# paragraphs on main's and 22.12's work merged into it count those lines once. cli.py 6 fewer: each side moved _main's
# parsing into a parsed of its own, so one stands, with release/next's command_at and the batch's None for wait,
# worktree and doctor, its docstring naming both readings (the batch's call and return in _main, its def line and two
# blank lines, and a line of its docstring counted once). guards.py 1: the shell dispatch keeps the sender runs
# check_outgoing found before check_git_programs judges each git program as a call of its own, which starts the call's
# state anew, so a sender run beside such a git command still takes its ticket.
# The Messenger importer's filtered chats from before the switch to encryption (2026-11-16): plugin 1 more, the core as
# it was. import_messages.py 1: SECTIONS names e2ee_cutover_filtered, on a line of its own, as filtered_threads is to inbox.
# 5.24.0, that change (17f42796, from main at 218da465) merged into release/next at d035d42e: release/next's ceilings
# (core 21807, plugin 48429) and its raise just above (plugin 1), measured: core 21807 and plugin 48430.
# Then each 120 more, from review round 4's finding 1, plan item 22.19 (an agent's program that loaded synthesis through
# importlib, __import__, exec, eval, compile or runpy was read as reaching none of its writers; a check a script or the CLI
# entered read the recorded transcript wherever it led): guards.py 97: _synthesis_loads 56 with 2 blank lines (what each
# loader a program calls is handed, through its arguments, the names it assigns, its own functions' parameters and the
# words it is handed, read for a name or a text that says synthesis, code that loads it, or a file whose code reaches it;
# a first version that took any string beside any loader held 24 ordinary commands of the 60-day replay), _joined_text 7
# with 2 blank lines (a path joined from strings), LOADERS 3, IMPORTS_IT 2, FILE_RUNNERS 1, LOADER_MODULES 1, MAY_LOAD 1
# and SAYS_SYNTHESIS 1 with their comment 7, _imports 5 more (a module loaded by the name it is written with, read as an
# import), _self_grant 9 more (the words a program is handed and the values the line gives; a program on the line read
# with the modules of its own it imports, held for one that writes through synthesis). approvals.py 23:
# _kept_by_a_harness 11 with 2 blank lines (a recorded path counts only inside the folders recorded beside it), remember 7
# more (the folders each harness keeps its records in, as the prompt hook's environment names them, recorded beside the
# path; Codex's archived rollouts among them, as review round 1 of 22.19 found), transcript 3 more.
# Then each 125 more, all in guards.py, plan item 22.21 and review round 1 of 22.19's finding 1 (a shell script a command
# ran, pytest's test files, `ipython -c` and `uv run` let a program import synthesis and name a writer unread):
# _pytest_reach 42 with 2 blank lines (the test files pytest collects and the conftests it loads, read for a writer
# approvals rest on, or synthesis loaded another way, unless a conftest above, or the test file itself, puts the
# synthesis home at a temporary path; pytest's walk pruned as pytest prunes it, and bounded by the call's time),
# _isolates_home 23 with 2 blank lines (that setting, read in the code: an autouse fixture, a test file's own fixture or
# test, or the environment set from a temporary folder as the file loads), _release_script 6 with 2 blank lines (the
# release's own scripts and the CLI's launcher, trusted as before: a first version held all 143 recorded runs of the
# launcher by its path), GRANTING 2 (the writers approvals rest on), _self_grant 28 more (a shell script run by a shell,
# by its path or sourced, judged as its command lines three scripts deep, the one the line writes as its bodies or as
# it stands, with $0 its path; one that cannot be opened waits; a Python script run by its path read as Python;
# pytest's runs), _bare 9 more (`uv run`, `poetry run`, `pipx run` and their like unwrapped, a .py file as Python runs
# it; ipython as Python), RUNNERS 4, PYTEST_VALUES 2 and TEMPORARY 1 with their 2 blank lines, check_self_grant 1 more
# (how deep a script it judges), less _script_file 1 (a text file with no first line is the shell's own script).
# Then each 20 more, all in guards.py, from 22.21's review round 1 (a writer, or a path of synthesis's taken, at a test
# module's top level ran before any fixture; a test file that isolated one test was trusted for all; the CLI's launcher
# was trusted beside any runtime): _at_import 14 with 2 blank lines (what a test module or a conftest runs as it loads,
# its function bodies left out, read for a writer, a path of synthesis's or synthesis loaded another way), _release_script
# 2 more (the launcher trusted only where the `current` it runs is the synthesis home's own), _isolates_home 1 more (a
# test file's own fixture counts only when autouse or every test requests it; nothing that runs at import, which a
# conftest's environment set from mkdtemp was), _pytest_reach 1 more (what runs at import leaves a file read).
# Then each 44 more, all in guards.py, from 22.21's review round 2 (writers that ran outside the tests were trusted as
# isolated: at load through an alias, getattr with the name written out or a helper the file calls; in xunit setup, a
# module-scoped fixture or pytest's hooks): _outside_tests 26 in place of _at_import's 14 (what runs outside a test:
# the top level and class bodies with the file's own functions they call, xunit setup and teardown, pytest's hooks and
# fixtures scoped wider than a function), _writers_named 22 (each writer named, under any name it is imported by and
# through getattr with its name written out, in place of a pattern of the names), _pytest_reach 4 more (a plugin of its
# own named with -p), XUNIT 2, and their blank lines.
# Then each 36 more, all in guards.py, from 22.21's review round 3 (a shell script's line of Python that reached synthesis
# was refused where a script file waits; two programs that only read were held): _module_path_is_synthesis 24 with 2
# blank lines (a PYTHONPATH whose folders shadow nothing Python imports from elsewhere, and supply none of the program's
# modules, but a synthesis byte for byte the guard's own, no longer counts against the program's proof),
# _synthesis_reach 8 more (getattr with the name written out read as that name: a writer is named, a read passes),
# _self_grant 2 more (on a line of a shell script, the two refusals of a program reaching synthesis wait instead).
# Then each 8 more, all in guards.py, from the same round (that module-path rule trusted a folder not there when judged,
# or one the line writes into or another of its programs may fill first, and a stand-in module the line writes beside a
# program on the line went unseen): _module_path_is_synthesis 3 more (each folder must be there, and the line write
# nothing inside it), _stand_in 2 more (a module the line writes where the program starts), _self_grant 3 more (the
# programs on the line that may fill a folder where the guard does not look, which leave a module path untrusted).
# Then each 11 more, all in guards.py, from the same round (the suite, run whole on a fresh clone, showed that rule judged
# what a folder hides against the guard process's own path, where a test runner had put a checkout's top-level folders):
# _found_elsewhere 10 more (with `installed`, only Python's own installation, its standard library and site-packages; with
# `portion`, a folder with no __init__.py counted only against a namespace package, since it hides no module),
# _module_path_is_synthesis 1 more (it asks that way, and no longer needs to pass over a conftest).
# 5.24.0, 22.19 with 22.21 (bb7e4b0f: programs that load synthesis another way, and shell scripts, pytest's test files and
# runners read as the programs they hold, from main at b8efb5ee) merged into release/next at fa5b19d6: release/next's
# ceilings (core 21807, plugin 48430), their raises in the seven paragraphs just above, from "Then each 120 more, from
# review round 4's finding 1, plan item 22.19" (120, 125, 20, 44, 36, 8 and 11, core and plugin alike: 364 each), and 3
# fewer each that the merge's own lines take away, measured: core 22168 and plugin 48791. guards.py 3 fewer: the line's
# assignments listed once, release/next's `given`, which 22.21's reading of what a program loads uses too (1), and
# _release_script 2 fewer (the CLI's launcher, which since 22.8 names the runtime it runs and the pinned interpreter, is
# trusted where install wrote it, in the home's bin, by the clause that trusts bin; the text comparison with the old
# launcher, which 22.8 removed, goes). The CLI's runner list, RUNNERS in "the runtime changes only on the principal's
# code" above, is RUNNER_PROGRAMS now, so 22.21's table of runners keeps its name; the two had shadowed each other.
# 22.22, prose that names the self-grant functions (2026-11-15, a peer Codex seat's program refused for strings it wrote
# to a file): core 21 more and plugin 21, measured, all in guards.py: _granting_text 18 (the program's code, a string
# kept where it is the bare name or a dotted path to it, an f-string for its expressions, comments out, every string
# kept for a program that runs one as code) with its 2 blank lines, GRANT_NAME 1 and RUNS_STRINGS 1, less nothing; the
# rule's own line changes in place.
# 22.22's review round 1: core 9 more and plugin 9, measured, all in guards.py. RUNS_STRINGS 2 (a program that starts a
# program keeps every string: node's child_process family, Python's subprocess, os.system, os.exec, os.spawn, pty.spawn),
# WINDOW_CLI 1 (`synthesis sends open` started by a program), _granting_text's docstring 2, _commands 2 (a `cat`
# heredoc's body kept for the file it writes, and its parameter), _unread 1 (that body read as the script it is) and
# _self_grant 1 (the bodies it reads, the window started by a program).
# 5.24.0, 22.22 (5018d0a1: prose that names the self-grant functions, from main at b8efb5ee) merged into release/next at
# 26a20de9: release/next's ceilings (core 22168, plugin 48791) and 22.22's raises in the two paragraphs just above (21 and
# 9, core and plugin alike: 30 each), measured: core 22198 and plugin 48821. The merge's own lines change in place: the
# parser takes release/next's reading mode and 22.22's heredoc bodies, and hands both to each reading and to _walk,
# which since 22.8 holds the loop 22.22's line sits in.
# 5.24.0, a call Codex's hook refused left out as Claude Code's is (the coordinator's ruling, 2026-11-16): core and plugin
# 3 more, all in guards.py: REFUSED_BY_HOOK 1 and its 2 blank lines (a hook's refusal in Claude Code's words and in
# Codex's, `Command blocked by PreToolUse hook: ` and `Tool call blocked by PreToolUse hook: `); _driver_events reads a
# line that holds one and leaves its call out, and _made_here leaves it out too, in place. Measured: core 22201 and
# plugin 48824.
# Then core and plugin each 3 more, all in guards.py: _globbed 3 (a bracket range Apple's Python 3.9 cannot compile, such
# as `[t-f]` in a program's list handed on its line, is the word as written, as the shell leaves it; the guard stopped
# on it there, found by the 3.9 suite on the integrated head). Measured: core 22204 and plugin 48827.
# 22.37, an autopilot run's own work counted against the principal's (feature/no-self-generated-loops, from main at
# 218da465), in its four paragraphs:
# Then the core 67 more and the plugin 93, so an autopilot run counts its own work against the principal's (plan item
# 22.37(d), the principal's rulings of 2026-11-16: when, over a day, the run adds more self-generated items than it
# closes principal ones, or the principal's open items rise two days running, it starts nothing new and asks the
# principal one line). autopilot.py 67: tally 31 (each item's origin and times read, the days' counts, the principal's
# answer, and whether the count stops the run), _recent 7 (a time inside the day; one that cannot be read counts
# nothing), stop_line 7 (the one line), turn_end_reason 6 more (the check asks for that line before the next item),
# WINDOW, ORIGIN, ADDED_AT, CLOSED_AT, DAY_COUNT and ANSWER 6, the module docstring 2 more, and the new section's
# heading 1 and its 7 blank lines. The plugin's 26 more are autopilot_cli.py's: cmd_cycle 25 more (the day's count
# written at its first wake, the refused advance with the one line, the note of items the count leaves out, said once,
# and the count on the ledger line and in the output) and NOTED 1.
# Then each 7 more, all in autopilot.py's brief, so a run its count stopped comes back at session start and after
# compaction as waiting for the principal's answer, with the one line, and names no next item: its count read 1, the
# test 1, that paragraph 4, and its docstring 1 more.
# Then the core 65 more and the plugin 74, from review round 1 of 22.37 (a stopped run that set itself blocked was held
# by nothing; a plan adopting origins mid-run was stopped with a false line; any dated "continue" released the run, read
# anywhere on the line; a stamp near the year 9999 ended cycle with a traceback and switched the turn-end check off).
# autopilot.py 65: _held 24 (the hold in any open status but paused: ask, name what moved after the count blocker's
# alert, or set blocked), _answered 12 (the principal's reply quoted, where and when, its first word, after the alert),
# _moment 11 (a time read once, None when it cannot be read or converted) less _age_seconds 5 (it reads through
# _moment), _asked 5 (the count blocker's latest alert), _label 4 and _names 2 (items named by number or place, at most
# ten), Plan 4 (each section's items read once per loaded plan: 3 in items, 1 in __init__; on a 630 KB plan the check
# took 17.3 ms without it and 9.7 with it), stop_line 2 more (the items it could not read), tally 1 more (rejected
# stamps, consecutive days), AHEAD, ALERTED, ASKS, MOVED_AT and QUOTED 5 less ANSWER 1, the module docstring 1, and
# the new functions' 12 blank lines less _recent's 2 and _recent 7; turn_end_reason 3 fewer (its stop request moved
# into _held). autopilot_cli.py 9: cmd_cycle 8 more (the stop said first on a wait, the refusal's terms, each item told
# once and a plan with no origins once), wake_prompt 1 more (start nothing new until the principal answers), TOLD and
# NO_ORIGINS 2 less NOTED 1, and 1 blank line fewer.
# Then each 5 more, all in autopilot.py, from review round 2 of 22.37 (with no answer, the stop lapsed once its 24 hours
# slid past the items that caused it): stop_line 3 (the reason for a question still waiting), tally 1 more (an open,
# alerted count blocker keeps the stop), and its docstring 1 more.
# 5.24.0, 22.37 (fe50e57c) merged into release/next at 1468fe34: release/next's ceilings (core 22204, plugin 48827) and
# 22.37's raises in the four paragraphs just above (core 67, 7, 65 and 5: 144; plugin 93, 7, 74 and 5: 179), measured:
# core 22348 and plugin 49006. The merge's own lines change nothing.
# 22.38, a deploy CLI's own script run by an interpreter (fix/deploy-interpreter-forms, from main at 218da465):
# Then each 20 more, all in guards.py, after a production deploy ran on 2026-11-16 with no approval asked, as `node
# node_modules/wrangler/bin/wrangler.js pages deploy dist ...`: the guard read an interpreter's script from the start of
# its path, so no deploy pattern matched it. _cli_names 13 (the names a CLI's own entry script answers to: its basename
# without its extension, a .bin shim's too, and the package it sits in under node_modules, by the name after its
# scope), CLI_BINS 1 (netlify-cli runs netlify, firebase-tools runs firebase, npm's npm-cli.js runs npm), _deploys 2
# more (the script read by those names, and its docstring), and the 4 blank lines between them.
# 5.24.0, 22.38 (0053af96) merged into release/next at fb665578: release/next's ceilings (core 22348, plugin 49006) and
# 22.38's raise just above (20 each), measured: core 22368 and plugin 49026. The merge's own lines change nothing.
# Then core and plugin each 63 more, all in guards.py, so Homebrew run by its full path passes as on main (the
# coordinator's ruling, 2026-11-16: 22.21 now reads brew's own script, and three rules read it as moving HOME or its
# folder). _moves_home 21 with 2 blank lines (HOME given a value in what the shell runs: never in a comment, an array's
# values or the words a loop walks), _moves_by_function 29 with 2 blank lines (a function moves the folder only when it is
# named for a folder builtin, or its body changes folder and it is called anywhere but in a command substitution),
# FOLDER_BUILTINS 1, check_self_grant 6 (that reading made once on the text as written, for every reading of it, whose
# values can break its quoting), and _cd_sources 2 (a printf -v of a literal name no cd reads sets nothing a cd reads).
# Then core and plugin each 47 more, all in guards.py, so a venv made and activated in one line passes (the coordinator,
# 2026-11-16: `python3 -m venv .venv && source .venv/bin/activate`, the setup lines and `bash setup.sh` waited on 22.8's
# rule for a sourced file it could not read). A sourced file not there stays not there unless a command before it on
# the line writes it. _venvs 24 with its 2 blank lines (a venv tool writes only scripts of its own: python3 -m venv
# with no file beside it standing in, virtualenv, uv venv, given no option this does not know), QUIET, EXPANDS and
# VENV_OPTIONS 4 with 2 blank lines, _walk 9 (a sourced file named plainly that is not there passes when no command
# before it may have written a file, or it is the activate script of a venv made earlier in its && chain with nothing
# written since; the count of commands that may have written a file, and each command's mark of whether one did before
# it), Run 1 (that mark, which a script it runs is read with), check_self_grant 2 (none ran before the line; before a
# command a program starts, any may have), _cd_sources 1 (zsh's path_dirs looks for such a file along PATH), and
# _own_text 2 (its reading from no folder, for the programs it hands on, no longer leaves the line unplaced).
# Then core and plugin each 14 more, all in guards.py, so the hook's normal call stays under 50 ms (the coordinator,
# 2026-11-16: 51.7 ms on the merged head against main's 47.9): _Pattern 12 with its 2 blank lines, a regular expression
# compiled the first time a call uses it rather than as the module loads, which took 9.4 ms of the guard's 12 ms load.
# 22.20 with 22.26, the guard's settings, the startup files and the harness programs (fix/startup-and-harness-writes, from
# main at b8efb5ee):
# 22.20: core and plugin each 124 more, all in guards.py, so an agent's write of the guard's own settings (config.json)
# or of a git hook waits for the principal's code (a review of 2026-11-15: a file tool rewrote either with no code).
# The settings' block 47: the comment 7, SETTINGS_KIND 1, SETTINGS_SAID 6 (what each holds, as a hold names it),
# _settings 3, _settings_said 3, check_settings_write 19 (a file tool's write bound to the tool, the file and all it
# writes), with 8 blank lines. The shell's 61, with 10 blank lines among them: Overdue 2 (a reading out of time names no
# folder), _judged 10 (a reading judged with the settings protected, without them, or alone), _reached 9 (which of the
# two a hold names), _named_files 14 (the code binds each file the command names as it stood), _settings_hold 16 (the
# hold, its code and its words). check_self_grant 8 more (with the settings protected, then without, then alone: 5; the
# settings hold 2; its docstring 1). _protected_roots 4 more (the settings among the folders while a command is judged
# for them 2, its docstring 2). _check 3 more (the file tools' settings check 1; a shell tool's own `workdir`, where a
# relative write lands, 2). _shell_writes 1 more, its docstring (`~` put in before a target is joined to its folder: a
# claimed file written as `~/...` was never looked at). In place: `paths.config_file` among SYNTHESIS_PLACES, a proof
# cached for its own folders in _shows, the approved-lines store named only where it is protected in _self_grant; hook.py's
# file tools judged without a config that cannot be read changes 2 lines in place.
# Then each 140 more, all in guards.py, from 22.20's review round 1 (a shell Codex started on a terminal, then a write typed
# into it with write_stdin, passed every shell guard): check_typed 32 (a poll and keys that start nothing pass; the text
# typed before and not yet submitted joins the line; an interpreter started with no script is judged on all it was typed;
# a shell's or another program's line goes through every shell guard where its session stands, a program's also as its
# input; a session the record does not show, one a typed line moved, or a shell in a container or on this machine by ssh
# lets only a reading line through; the hold, its code and its words), _typed_session 35 (how the session started and
# what was typed into it since, read back from the record's end within 32 MB and the call's time, from function calls and
# code-mode scripts), _typed_into 17 (what the session reads typed text as, after its start's cd), _logs_in_here 10 (an
# ssh that may log in to this machine), _only_reads 8, _js 4; the section's comment 5 and its constants 11 (STDIN_TOOLS 1,
# STDIN_QUIET 1, EDITING 3 with its comment, STATE 2, JS_TEXT 1, JS_CALL 1, TYPED_BACK 1, REMOTE 1); 16 blank lines;
# _check 2 (write_stdin dispatched to check_typed). In place: `guarded` holds write_stdin when the config cannot be read.
# 22.26: core and plugin each 164 more, so an agent's write of a shell's startup files, Claude Code's shell snapshots or a
# harness program waits for the principal's code (a review of 2026-11-15: a written ~/.zshenv ran the agent's code before
# an ordinary `ls`, and the doctor ran an agent-written codex that wrote the runtime). paths.py 8: PROGRAM_DIRS 3 with its
# comment 2, PROGRAM_PLACES 3, 2 blank lines (the vendors' known places, read by the doctor and the guard alike);
# doctor.py 4 fewer (KNOWN_LOCATIONS built from them). guards.py 160: the settings block's comment 7 more (why each new
# kind runs with no code), SETTINGS_SAID 7 more (each kind's words and what a change there does), STARTUP 1, HARNESS 1,
# KEPT 1, ZDOTDIR_SET 1, SETTINGS_MAPS 1; _settings 1 more (its docstring); _settings_map 50 (the startup files, also in
# the folder ~/.zshenv names as ZDOTDIR and the files BASH_ENV and ENV name, the snapshots folder, and each harness
# program at every folder on PATH and in the known places this user can write, through each link, with its installer's
# folder and a launcher's own files beside it, read once for the environment); _kinds_at 3; _runs_at_start 4 (sourcing a
# startup file or a snapshot reads it); PACKAGES 1 and CHANGES 2 with _installs 18 (an installer told to change a harness
# program); _writable 9 (a folder only the system writes takes no agent write); _expanded 4 (a path as a shell expands
# it); _settings_said 6 more (by kind, at most three paths a kind, and what a change there does); check_settings_write 2
# more (its docstring, the kind in its words); _settings_hold 1 more (its docstring); _reached 14 more (a folder a write
# changes whole, a path the command names, the program an installer changes); _unread 1 more (a startup file a shell
# runs is read); _joined 6 more (a part whose text a statement does not hold is not looked for, so judging stays in its
# time with some 60 more paths); _self_grant 5 more (an installer 2, a launcher naming where its program is kept 1, a
# name the command does not hold is not looked for 2); 14 blank lines. In place: a protected path outside the home folder
# has no `~` spelling in _self_grant (one matched any `~` in a program); _spellings keeps each part's text beside its
# pattern and reads no variable a statement gives a value; check_self_grant makes no settings hold of a wait that the
# settings alone do not change.
# Then each 26 more, so that judging a recorded command with some 60 more protected paths takes about as long as before
# (the same 1,500 recorded commands, two rounds each: without these a median of 3.8 ms and 12.3 s in all, against 2.0 ms
# and 7.5 s on the head before 22.26; with them 2.3 ms and 8.1 s): paths.py 9 (spelled keeps each path as compared, 6,
# and SPELLED 1, with 2 blank lines); guards.py 17:
# _protected_roots 3 more and ROOTS_MEMO 1 (the protected paths read once for the environment), _env_key 7 with 2 blank
# lines (the variables they are read from, which _settings_map now asks, 2 fewer there), _spellings 5 more and ANCHORS
# 1 (a root's real path asked once a call, and the variables that hold a protected path found once, each value spelled
# once rather than once for every root). In place: _self_grant asks once a target whether it is the agent's own, not
# once for every protected path.
# Then each 3 more, all in guards.py, from the 60-day replay of 22.26: _self_grant 1 and _python_writes 1 (a harness's
# own variables that name its program or a startup file, CLAUDE_CODE_EXECPATH and BASH_ENV, hold no program that reads
# the environment or hands it to a child: every such program that writes and that the reader could not follow waited
# in Claude Code), _settings_map 1 (the
# ChatGPT and Codex apps held at the folder that keeps their Codex CLI, which KEPT no longer takes as the whole app). In
# place: _self_grant's names are whole paths, so muse-bin-<version> or ghostscript no longer names muse or gh.
# Then each 11 more, all in guards.py, so Codex's commands are judged as fast as before (800 recorded Codex commands:
# 8.0 s in all without these, 5.2 s with them, against 5.3 s on the head before 22.26): _harness_own 7 with 2 blank lines
# (the real paths of the startup files, snapshots and harness programs read once for the environment, where the reader
# had asked every path's kinds for every protected path), OWN_MEMO 1, and _env_key 1 more (its clearing). In place: the
# reader asks a path's real path once a call (`_real`), not once for every protected path.
# 5.24.0, 22.20 with 22.26 (afc85024) merged into release/next: release/next's ceilings (core 22492, plugin 49150) and
# its raises in the paragraphs just above (each 124, 140, 164, 26, 3 and 11: 468), measured: core 22960 and plugin
# 49618. The merge's own lines leave each at that sum: guards.py the same (the workdir read once, release/next's way, by
# its real path, 2 fewer; the state 22.26 adds to check_self_grant on a line of its own beside release/next's HOME wait,
# 1 more; a startup file or a snapshot a shell runs or sources is not read as a script of its own in _self_grant, as
# 22.26 reads it in _unread, 1 more); paths.py 4 fewer (INSTALLS read from PROGRAM_DIRS and PROGRAM_PLACES, so the known
# places are written once); doctor.py 4 more than the sum (both sides moved KNOWN_LOCATIONS into paths, and its 4 fewer
# were counted on each side). 22.26's STARTUP, the startup files, is STARTUP_FILES here: release/next's STARTUP names the
# variables that change how a program starts, and the two bound one name.
# 22.32, a program under the name of a command the guard judges by name (fix/known-command-look-alikes, from main at
# 218da465):
# Then each 227 more, all in guards.py, for 22.32 (a review's C9: a script of the agent's named like a command the guard
# judges by name, run by its path or found first on PATH, was judged by that name and never read, and replaced the
# runtime's guard in nine forms of nine): _look_alike 36 (a command word found as the shell finds it: by its path, on
# each search path the line has, a builtin in the shell's own place excepted, a word written as a pattern expanded; a
# file the line copies or links there judged as what it copies, one it writes itself counted as a script), _installed 23
# (the commands that really are scripts, where their installer puts them: root's own and the runtime's launcher by their
# own names; in a folder the user writes only the names that installer provides: an npm package's bin, an interpreter's
# version manager shim, a Homebrew formula's script in Homebrew's Cellar), _as_run 17 (the command a look-alike really
# is, from its `#!` line), _root_owned 15, _search_paths 13 (PATH as the line sets it, `$(pwd)` put in), _made 12 (what
# a command writes, and what a copy or a link copies: the replay of 2026-11-16 found a real interpreter linked into a
# folder and run there held), _runnable 10 and _compiled 8 (a file the shell may run, and whether it is compiled, by its
# first four bytes, each asked once a call), _trusted 6, LookAlike 4 (the hold names the script and the name it took),
# the comment and the constants 17 (COMPILED, BUILTINS, SHIMS, SHIM_ROOTS, NPM_BINS, BREWED, BREWS), and the new
# definitions' 21 blank lines; _commands 33 more (the line's search paths and what it writes, each program word looked
# at, the command a look-alike really is put beside it, the line's words looked at again at its end, `find -exec`
# started as from PATH), _parse 6 more (the same for a line read only in pieces), _bare 4 more (each program word it
# takes off, kept), _self_grant 2 more (the hold's words for a look-alike).
# 5.24.0, 22.32 (4d322d09) merged into release/next: release/next's ceilings (core 22960, plugin 49618) and its raise
# just above (227 each), measured: core 23194 and plugin 49852. The merge's own lines leave each 7 above that sum.
# guards.py 5: release/next reads a line in _walk, a starting point at a time, where 22.32 read it in _commands, so its
# closure that puts a look-alike's command beside it is _looked, beside the walker (1 more: its blank lines), the walker
# names the reading's line state (1), and _commands takes that state on a line of its own (1); and a shell script read
# line by line (22.21) names, when refused or held, the name a look-alike took (2). install.py 2: the launchers keep
# HOMEBREW_PREFIX, HOMEBREW_CELLAR and the version managers' roots, which 22.32 reads to find a command its installer
# keeps as a script (the runtime reads only what its launchers keep). The line's search paths and what it writes are
# kept in the reading's own state, so its scripts and its second, physical reading share them.
# Then each 1 more, in guards.py's check_self_grant: when the pass without the settings runs out of the guard's time, the
# wait the pass with them found stands, and the pass with the settings alone is not begun (the rituals' scripts, read
# whole with every module of theirs, took 2.3 to 2.8 s in the first pass: the second ended unfinished, and its words,
# out of time, replaced the first pass's, which name what the program reaches).
# The catalog dates, the deploy guard's date check on the article catalogs the sites publish from (fix/catalog-dates, from
# main at 218da465):
# Then each 74 more, all in guards.py, so the date rules reach a site published from a JSON catalog by upload (2026-11-16:
# an article's published instant kept only in its catalog, a personal site's build reading that catalog from whichever
# worktree its command names, and a change on origin's main before its upload were each outside the date check):
# _catalog_dates 27 with 2 blank lines (each catalog article's published time or documented instant, at a commit or in
# the working tree; unreadable blocks), _rendered_checkouts 18 with 2 blank (the checkout a deploy command hands its
# build in a variable, else the default; a value it cannot follow blocks), _published_head 7 with 2 blank (the HEAD the
# last approved deploy kept), check_dates 8 more (catalogs read beside front matter and checked as config, the published
# base from that HEAD), check_deploy 7 more (the renders map checked as config, each rendered checkout compared with its
# own last approved deploy), _record_deploys 1 more (the record keeps the HEAD it was approved at).
# 5.24.0, the catalog dates (940f3c7f) merged into release/next, after the site topology (997fc2d7), which changes no
# code: release/next's ceilings (core 23195, plugin 49853) and the raise just above (74 each), measured: core 23269 and
# plugin 49927. The merge's own lines change nothing.
# Then each 5 more, all in guards.py, so a script that only hands its words to the real interpreter is that interpreter
# (CI's Apple job puts Apple's Python first as `python` by a two-line script, since a link breaks Xcode's shim; judged
# as a look-alike, its `"$@"` lost the program it hands on, and an ordinary read through it waited): HANDS_ON 1, and
# _installed 4 (the hand-off read from the script, to a compiled program of that name root installed, 3; its docstring 1).
# Then the plugin 11 more, all in the root conftest.py: no_synthesis_launcher_of_this_mac 9 and its 2 blank lines (no
# test finds the Mac's own synthesis launcher on PATH, since 22.32 looks a command up there and that launcher is no
# test home's own).
# The integration review of 5.24.0 (release/next at 9527c158), its four blocking findings fixed on release/next:
# Then each 199 more, all in guards.py. Finding 1, CI's Linux runners: a command found in a system folder through links
# root installed is that command whatever the file it reaches is named (Ubuntu's /usr/bin/open, through
# /etc/alternatives to the script xdg-open): _system_chain 14 (the link, each link it leads through and the file it
# reaches, all root's), _installed 5 more (the chain asked before the name rule 2, its docstring 3). Finding 2, the
# folder and HOME rules read only what the shell runs: _aliased 12 (an alias is one a command on the line defines, by
# `alias`, through builtin or command, or in zsh's aliases table, with its value), _cd_sources 5 more (the aliases read
# from the line's commands; for a text the parser cannot read, only an `alias name=` where a command would start, and a
# CDPATH it cannot read unplacing any cd in it; its docstring), _commands 4 more (what a line sets up is still read when
# its text cannot be lexed), _moves_by_function 1 more (its docstring: a cd outside every function's body is the line's
# own, as 6cb0a2c1 said; the rule itself stays one line), _shell_fed 12 (the heredoc bodies a shell runs: fed to a
# shell, source or eval, itself or down its pipeline), _moves_home 14 more (a heredoc's body counts where a shell runs
# it or inside a command substitution, an unquoted body's substitutions always; what echo or printf only print gives
# HOME no value but by ${HOME:=...}), _clause 15 and _uncased 26 (a case statement's word, patterns and esac taken out,
# a pattern list read only where a `)` closes it on its line, so a list of notes is no pipeline of scripts), and _lex
# none (a process substitution read as a file's name with its command run, in the branch that reads `$(...)`, so
# `diff <(...) file` runs no `file`). Finding 4, the narrower holds: HOMES, PYTEST_ASKS and PYTEST_INIS 4,
# _homes_apart 29 (the words in front of a program, assignments and env with -i or -u, put HOME and each folder
# synthesis finds a protected place under at absolute paths apart from every protected folder; a home spelled with ~,
# a variable or a substitution but mktemp's proves nothing), Run 1 more and _walk 1 more (those words kept as written),
# _self_grant 1 more (the rule handed to the pytest reading), _first_conftests 12 (the conftests pytest loads at its
# start), _test_reach 5 (what a test file or a conftest reaches, asked from two places), _pytest_reach 33 fewer and
# _pytest_read 50 (the reading made once a call and pass, as a line of nested scripts asked it 384 times; asked only for
# its version or its help, the conftests at its start read for what they run outside a test; a computation of each
# file's reach that nothing read taken out), _claude_parts 1 more (its two folders read once a call: the same line built
# them 13,188 times, and it now judges in 2.1 s where it took 2.8 against the guard's 3). The new definitions' 20 blank
# lines.
# Then each 4 more, all in guards.py, so the narrowed rules let through nothing the old ones held: _moves_by_function 2
# (a function whose body is no brace group, `f() if ...; fi`, may hold every word after it, and FUNCTION finds such a
# body), _aliased 1 (`${X}alias` is `alias` where X is empty), _claude_parts 1 (its folders kept for the variables that
# place them rather than for a call, since a check run outside a call's own start would keep another call's); an echo's
# arithmetic still gives HOME a value (no line).
# 5.24.1 (2026-11-17), each 139 more, all in synthesis/, for BACKLOG A5, A7, A8 and A9:
# A9, the upgrade from 5.23: paths.account_home 4 and its 2 blank lines (the account's home as the user database names
# it, never HOME); approvals.transcript 4 more (a note 5.23's prompt hook wrote, naming no folders, read against each
# harness's folders under that home) and _kept_by_a_harness 1 more (its docstring says so).
# A5, the hooks follow the Mac's newest Python: install.py 8 (`import glob` 1; FRAMEWORKS and TESTED 2, each python.org
# version a candidate and none newer than the checks test; pinned_python 5 more, the newest final release of those
# accepted, read from each, its docstring 2 of them). One command, one code: approvals.request 6 more (the call's code
# taken first, its first request listing afresh what the call asks, a later one listed beside the first), CALL 1 and
# one_code 12 (every request filed while one call is judged takes one code; a call inside another files under the
# outer's), _entries 5 and _keys 2 (the requests a code carries), their 7 blank lines, grant_from_prompt 1 fewer (each
# request the code carries granted, in a loop that replaced the single write), answered 4 more (a program's own check
# finds its request among the code's others and leaves those for their own checks); guards.ASKS_CODE 1 and _one_code
# 15 with its 4 blank lines (every check of the call judged, a refusal what it gets, the waits said together), the
# file tools' chain 1 more (judged the same way; the shell's chain is the same length as a tuple of checks).
# A7, one approval per send: guards._judged_send 1 more (the hold says the code is the principal's only approval).
# A8, the Mac's security: doctor.PROTECTIONS 9 (FileVault, the firewall, System Integrity Protection and Gatekeeper,
# each with what says it is off or on and the one step that turns it on), SSH_SHARED 1, check_security 45 (the home
# folder and ~/.ssh open to no other user, no private key readable by one, the four asked at once, a warning per thing
# naming its fix), their 4 blank lines, and run_checks 3 more (the check started beside the rest, its lines added).
# Then each 66 more, all in synthesis/, for the integration review of 5.24.1 (its one round): finding 1, a code names
# exactly what it grants: approvals.request 9 fewer (a request inside a call joins the call's and returns the code the
# call said, made on its first request), _new_code 3 and _file 10 (the call's requests filed together, under a pending
# code only when that code carries exactly them), one_code 3 more (the code said and the code filed kept apart), void 1
# more (its docstring: a code carrying the voided request beside others goes with it; the match itself stays a line),
# guards._one_code 5 more (an approval a later check cannot verify said with the call's other waits; the code filed put
# in place of the code said, only by the call that files); finding 2, the doctor's false warnings: _private_group 10 (a
# group of the user's own lets no one else in) and check_security 1 more (a folder judged where a link leads, the files
# of ~/.ssh only when the folder is open), SSH_SHARED's comment 1 (public and Finder files); the notes:
# check_interpreter 19 (the Python the hooks run, and a newer python.org version the installer passed over, with why
# and the steps that let it be pinned) and doctor's `import glob` 1; install.final_version 9 and pinned_python 8 fewer
# (an interpreter's version read in one place for both); approvals._account_folders 10 and transcript 3 fewer (the
# account's home looked up only for a note that names no folders, none for an account the user database does not know);
# guards._protected_roots 1 more (Codex's archived rollouts). The new definitions' 12 blank lines.
# Then each 10 more, all in doctor.check_interpreter, for the review's round 2 (its last): the hooks' own Python asked of
# interpreter_problems before it is run, each python.org version read from its folder's name and never by running it
# (the doctor had run the interpreters it then reported this user could rewrite), and each faulty folder named, one above
# the version's own fixed alone, so the warning goes once the steps are run.
# C1, the guard's sandbox, part 1 (2026-11-18; the principal's eight rulings of 2026-11-15 on that day's design note):
# the core 251 more, the plugin 254. The layout (design 4.1): paths.approvals 5, install_dir 3 and requests 3 (the sealed
# approvals and install folders, and a shell's requests beside its state), MOVED 4 (each sealed record's name in state/
# and in approvals/), old_approvals 12 (the old layout, a line store the config placed elsewhere among it, found while
# approvals/ is not there), line_allowances 1 fewer and old_line_allowances 5 (the store sealed; where an older release
# kept it, read once), harness_settings 8 (each harness's hook and sandbox settings and the launch agents, whose writes wait
# for the code), their 2 comment lines and 14 blank lines; install.move_approvals 20 (the move, once, nothing deleted) and
# install 1 more (it runs beside move_board), 2 blank lines; hook.main 7 more (the hook names itself the requests' filer,
# and its first event moves the old layout).
# The hook as the only writer (design 2.3 and 4.5): approvals.Sealed 3 and _sealed 4 (a process that cannot write the
# folder spends nothing, and says why), IN_HOOK, SHELL and EFFECTS 3, _folders 3 and _request_file 5 (two folders of
# requests, the hook's taking a code a shell planted beside it), request 2 more (an effect's request carries its subject),
# _file 3 more (filed where its filer may, never under a code the hook holds), _expire 1 more, grant_from_prompt 4 more (a
# shell's named as one, effects kept apart, the session typed in), showing 26 for typed 22 fewer (the record's read also
# says where it found the prompt), held 4 and backed 12 gone for granted 12 and _muse 4 (ruling 6: no approval in a Muse
# session), _backing 11 and unbacked 3 with consume 4 fewer (one reading of the record and one wording of an unbacked
# grant, for the spend and the read-only check), answered 3, void 2, alone 4 and _spend 2 more (each sealed write named),
# _ledger 7, ready 18 and apply 13 (granted.jsonl; the effect grants a session's record backs, applied once and given back
# if they fail), 7 comment lines and 23 blank lines; hook.apply_effects 14, _line 5, _window 5, _batch 7 and EFFECT 1 (what
# each code applies), MUSE 3, user_prompt_submit 6 more, pre_tool_use 6 more and stop 4 more (effects at the prompt, the
# next tool call and the turn's end; Muse's notes), 12 blank lines; commit_check.unapproved 5 fewer (it files the request
# and writes nothing); cli.cmd_sends 9 fewer, _batch 13 fewer and cmd_approvals 3 more (the commands ask, close by a mark,
# and the listing reads both folders); sends.window_request 9 and batch_request 16 for window_refusal 7 and batch_refusal
# 17, APPLIED 2, _closed_file 2, _closed 8 and close_mark 2 (a close mark that only ends), filed 6 (the hook's record of a
# batch's code), cli_calls 25 and close_batches 8 gone, 6 blank lines; sessions.lost 3 more (the loss read as a grant, an
# unbacked one said why); guards.check_outgoing 28 fewer (no hold of the sends commands), SYNTHESIS_WRITES 2 and
# SYNTHESIS_PLACES 2 more, _protected_roots 2 more, SETTINGS_SAID 2 and _settings_map 1 more (the harness settings). The
# plugin's 3 more: local_messaging._close, the review read as a grant, an unbacked one said why.
# Ruling 2, a command outside the sandbox waits for the code of exactly it: guards.UNSANDBOXED 1, check_unsandboxed 17 and
# its 5 comment lines, the shell's chain in _check 1 more, 4 blank lines.
# Then each 126 more, all in synthesis/, for the rest of part 1 (design 2.3 and 4.5). The guard's settings:
# cli.config_change 27 (what a settings file changes, key by key, and what the principal's code binds) and cmd_config 27
# (`synthesis config apply`, on his code for exactly that content, outside the sandbox), the parser 4 more, 4 blank lines;
# guards._config_apply 12 (the launcher's own settings line needs only the code of the change) and _launcher 12 with
# _release_tool 7 fewer (the runtime's own launcher, read in one place for both). An MCP tool's writes: guards.MCP_WRITES 2,
# MCP_PATH_KEYS 2 and check_mcp_write 13 with their 4 comment lines (judged by its path arguments, as the file tools are);
# the dispatch's line in _check keeps its length. The installer: install._unwritable 12 and install 4 more (it refuses,
# naming the folder, where it cannot write the sealed runtime, rather than install half). The new definitions' 8 blank
# lines in guards.py and 2 in install.py.
# Then each 3 more, in cli.config_change: the file an agent names is read as a regular file opened without waiting, and
# one over a megabyte is refused (a FIFO there held the guard to its deadline).
# Then each 4 more, all in install.py (design 4.1: install/ holds what only the installer writes): move_approvals 3 more
# (install's own record of what it replaced moves there once) and uninstall 1 more (its report names the approvals it
# keeps); the record read and written there keeps its lines, and so does install._unwritable, which now leaves no folder
# it made (a refused install had left an empty bin/, which showed a runtime had been there).
# 22.9, part 2 (2026-11-18): the guard's sandbox, its two administrator files and their check (design note 22.9, 4.2,
# 4.3, 4.6 and 4.8; the principal's rulings of 2026-11-15): core 696 more and plugin 753, all new behavior that nothing
# existing carries. sandbox.py 630, one module so the folder move changes the sealed set there alone. The sealed set
# and the two files: tilde 4, _harness 14 (each harness's records, settings and programs, the note's 2.1), sealed 3,
# _rule 5 (a permission rule's // before an absolute path), claude_managed 8 (the note's 4.2), codex_rules 9 (the
# profile's read-only folders, every ancestor of a sealed one included), managed_hooks 9 (the plugin's hooks as Codex
# runs them, held to hooks/hooks.json by a test, since the runtime carries no hooks.json), codex_requirements 16 (a
# profile of its own in the table form Codex 0.169 reads, no full access, the guard's hooks managed), expected, target
# and staged 6, install_command 5 (the one sudo command). Judging them: admin_problems 16 (root's, with every folder
# above it), _same 7, _outranked 19 (an MDM profile above a file, a Claude Code drop-in merged over it), judge 19 (off,
# staged or installed, each problem with its one step), managed_hooks_hold 3, profile_rules 13, holds 3 and
# profile_problems 12 (the Codex profile setup writes), codex_config 6, in_sandbox 12 (macOS's sandbox_check). The
# probes of `doctor --seal`: _refused 2, _create 15, _append 9, _rename 14 and _delete 20 (each move or delete undone at
# once, a deleted file copied out first), _child 15 (a shell and a background child), _files 2, _hook 30 (the hook run
# with a made-up prompt, any grant or record it wrote put back), _landed 5 and _broker 16 (launchd and LaunchServices asked to write for
# the shell), probes 62, _remove 10. The configuration read: _commands 34 (every hook, MCP server and launch agent),
# _paths_in 11, _write_area 10, loose_commands 6, hooks_path_overrides 19 (a repository's own core.hooksPath),
# config_read 25. Beside them the constants 20 (HELD and PATHLIKE among them), imports 14, the docstring 5, the sealed
# set's comment and two section comments 6, and 91 blank lines. doctor.py 66: check_sandbox 19 (the one line: off,
# staged, or installed and holding the keys), check_codex_managed_hooks 7 (no approval waits on hooks Codex runs by
# policy), check_seal 17 (the probes inside a sandbox, the configuration outside one), _TELL 1, harness_checks 2, main 10
# (`--seal`), a section comment 1 and 9 blank lines. The plugin's 57 more, in setup.py: stage_sandbox 24 (each file's
# bytes staged, the command for each, what is installed verified), _seal 19 (the profile's seal rules, a rule of the
# person's own named and kept), codex_overlay 3, main 4 (the `sandbox` command, the staging in every plugin run, no
# restart line for it), the usage line 1, a section comment 1 and 5 blank lines.
# Then each 31 more, all in sandbox.py, for a route the note's 4.6 left open: with unsandboxed commands allowed (D2), Claude
# Code honors a repository's settings that loosen its sandbox (an `excludedCommands` entry, which no hold of the guard
# sees), and a repository's hooks and MCP servers run outside it. PROJECT 1 with its comment 2 (every repository's
# `.claude` settings and `.mcp.json` denied to an agent, through the managed deny rules, claude_managed's same lines),
# _repos 8 (the workspace repositories), _claude_settings 5 (the user's and each repository's settings files), _excluded
# 5 and config_read 4 more (the seal check's `excluded` row), _commands with each repository's hooks and .mcp.json in the
# same lines, and 6 blank lines.
# Then each 7 more, all in sandbox.py, for the same route one level up: claude_json 5 with 2 blank lines (Claude Code's own
# ~/.claude.json, which holds the user's and each project's MCP servers, denied to the file tools and read-only to Codex's
# shells, in the lists that already name each harness's settings, and tried by the probe set).
# 5.25.0 merges part 1 (feature/sandbox-seal) and then part 2 (feature/sandbox-policy), each itemized above from
# 5.24.1's ceilings (core 23692, plugin 50361); the merges themselves add no line: core 24810, plugin 51539.
# Then each 16 more, for what part 2 and the doctor still read from the layout before part 1: doctor.check_approvals_layout
# 13 and its 2 blank lines (design 4.1: a layout that has both the old records and approvals/ fails, and what waits for
# the move is named); guards.SYNTHESIS_WRITES 1 more (the seal check's probes, sandbox's writers, a line of their own).
# The browser accounts read from approvals/, the codex board line judging the sealed folder, and sandbox._hook watching
# grants/, effects/ and records/ (its docstring 1 more, the import it no longer needs 1 fewer) keep their lines.
# Then each 15 more, all in sessions.py, for a Muse session's sub-agents, which the archive never held (B5's builder
# found them): natives 7 (each session's subagent/ folders found 1, each listed with one closed to it named 6), _place 6
# (a sub-agent filed where its parent ran, read from the parent's record), export_file 2 (its role and its parent);
# _identity keeps its lines (named after its parent session, as Claude Code's are).
# Then each 10 more, all in guards.py, for a workflow's agents' records, one folder below subagents/, which the browser
# rules never read (B5's builder found them): _agents 11 and its 2 blank lines (each sub-agent record, a workflow
# agent's included, written since a time), _record 2 more (its docstring 1; a workflow agent's own record looked for
# below 1), _shared_tabs 4 fewer (the folder's listing is _agents'), _made_here 1 fewer (the import it no longer needs;
# a record last written before the tab was made is not read, which keeps the read within its budget).
# BACKLOG B5 (the principal's ruling of 2026-09-23: check the search budget before a research fan-out, after six research
# agents used up one session-wide web-search budget, each taking it for its own), each 155 more, all in synthesis/.
# sessions.py 115: the section's heading 1 and its comment 7 (one budget for a session's searches, and what names a search
# in each harness's records, as measured on this Mac); SEARCH_TOOLS, SEARCH_ITEM, SEARCH_MARKS and CLIENT_ONLY 4 (each
# harness's search tool, a Codex item's type or kind, the bytes a row must hold to be parsed, Muse's mode said once);
# _below 7 (the files under a sub-agents' folder: its line and docstring 3, a folder in it that cannot be listed named and
# one not there holding none 3, the files 1); _threads 23 (a Codex thread's sub-agents' rollouts and theirs: its line and
# docstring 3, the map 1, only rollouts named since the thread began 3, each first line read 3, one that cannot be opened
# named, as it may be one of them, 3, a first line still being written passed 2, each filed under its parent 2, the walk
# down from the thread 5, the rollouts 1); searches 65 (its line and docstring 8; the session's own record where the
# prompt hook recorded it, else where a harness keeps it, 6; none said, with a folder it may be in that cannot be listed,
# 3; the sub-agents' records by harness, a Codex session's looked for in every folder of Codex's, 6; a folder or rollout
# that cannot be read said 4; each record read through its harness's adapter, a row that names no search left unparsed,
# each call counted once by its id, Codex's item events beside the adapter's records, and Muse's mode, 24; the reading's
# folder, where it would file an image a row holds and, dry, writes none, 1; a row no adapter can read, and a record that
# cannot be opened, said 5; Muse outside its client mode or naming none, and Codex with no item event, said rather than
# counted 0, 7; the count 1); and the 8 blank lines (2 before the heading and 2 before each definition). cli.py 40: cmd_searches 34 (its line and docstring 5, the import 1, the session, the budget
# and the config file read once 1, no session, no agents and a budget that is no whole number said as errors 6, the count
# or why it cannot be told 4, no budget said 3, a budget against a count not told refused 5, what is left and each
# agent's share, rounded down, 3, a share of one or more passing 2, a share under one refused, with the next step for
# none left and for some, 4), its 2 blank lines, and the parser 4 (the command, --agents, --session after it as before
# it, its function). guards.py none: SYNTHESIS_WRITES names cli.cmd_searches and sessions.searches in its two lines (a
# test reads synthesis's writers from the source).
# 5.25.0 merges BACKLOG B5 (feature/search-budget) last, itemized just above from 5.24.1's ceilings (core 23692, plugin
# 50361); the merge itself adds no line: core 25006, plugin 51735.
# Code may grow past these only with an itemized reason here (Rajiv, 2026-10-20: raise the ceiling, itemized, rather
# than consolidate first).
# Then the plugin 1 more, in setup.py: codex_overlay's docstring says the Codex profile's read-only rules come only
# with `seal`, which `setup.py sandbox` passes (5.25.0's integration: whether Codex runs its hooks inside its sandbox
# is what that step tests first, so no release's install seals Codex before it). Then the plugin 2 more, in setup.py's
# _seal: its write rules (the requests folder a Codex shell files into) are written at every install and its read-only
# rules only by the sandbox step, and the note for writes alone says so.
# Then each 35 more, for review round 1 of 5.25.0, in synthesis/. approvals.py 14 (finding 2, a shell's request planted
# under a code the hook had shown, once the hook's request expired, granted by that code): hooks 3 (a code's first digit
# says who filed it), _request_file 2 (the hook's sealed request read first under any code, as a release before drew
# the hook's first digit from 0 to 9, and a shell's only under a shell's code: its docstring 1, the sealed path 1),
# _new_code 1 (its docstring; the digit by who files), _file 1 fewer (a retry keeps only a code of
# its own shape, never one typed already; the loop that drew a new code over the hook's goes), grant_from_prompt 1 (it
# marks each code it grants answered, and removes that code's one request), answered 5 (a typed code answers each request
# it carried when first answered, once, in a sealed mark: its docstring 2, the mark's check 1, the mark written 2; the
# mark is read in the line that names the request's file), transcript 1 (finding 3: before the move, the record where the running release keeps
# it), and 2 blank lines. install.py 9 (finding 3, an install that waited for the code had moved the records already):
# _move_records 9 (the two moves, just before the switch), _install_locked 3 (called there, and where no switch is
# needed), install 5 fewer (the moves at its start go), and 2 blank lines. paths.py 6: moved 5 (the move's own last
# write says it is made, so a code answered before the switch never stops it), old_approvals 1 fewer, and 2 blank
# lines. cli.py 1 fewer: cmd_approvals lists the codes `pending` names, a shell's named by its folder. sandbox.py 7 (the round's notes): the import 1,
# claude_managed 2 (the three synthesis folders a session writes named in Claude Code's write area, as Codex's profile
# names them), install_command 4 (the staged file's SHA-256 checked before root copies it). doctor.py none (its layout
# check reads the same mark). And the plugin 2 more, in setup.py's stage_sandbox (finding 1: every plugin or full run
# sealed Codex's profile): `seal` its own parameter, passed only by the `sandbox` command, and its docstring.
# Then each 3 more, for review round 2 of 5.25.0, in synthesis/: approvals.py 1 fewer (grant_from_prompt marks every typed
# code, one that matched no request included, in the two lines that marked a granted one), sandbox.py 2 (ROLLOUT, where
# the doctor and an ordinary setup run point instead of printing the install commands, which only `setup.py sandbox`
# prints after the pilot), install.py 2 (approval: while a release before 5.25 runs, why its prompt answers "Not granted"
# to the code); guards.py none (SYNTHESIS_WRITES names install._move_records in its two lines) and doctor.py none (its off
# line reads ROLLOUT). And the plugin 2 more, in setup.py's stage_sandbox (an ordinary run's staged and dry-run lines
# point to the rollout, without the commands).
# BACKLOG A10 (5.25.1; three false holds a Codex session met on 2026-11-18), each 27 more for its help requests, all in
# guards.py: NO_HELP 4 and its comment 6 (a script the runtime carries, asked by the plain interpreter for --help or -h
# alone, needs no -s; the carried scripts that answer none), _answers_help 6 (its line and docstring 3; the runtime's
# copy of a script, a carried skill's Python, never the kit's or one of NO_HELP, 3), _plainly 1 more (its docstring: a
# help request may load the user's own site folder), _self_grant 1 more (`asks`; args moved above `unplain` keeps its
# line), check_self_grant 1 more (what the readings that held a command name, kept for its hold), _reached 4 more (its
# docstring 1; the settings those readings name, before every setting is named, 3), _settings_hold none (the parameter
# that hands them on), and 4 blank lines.
# Then each 4 more, in guards._self_grant, for a record of a hold: the refusal of a line that carries a pending code says
# why the line may not (it may hand the code to a program that types into a session or writes its record) and how to
# record a hold, with the code left out or through the harness's file tool, which writes only the file it names.
# Then each 32 more, all in guards.py, for a forward's quoted header: the section's comment 5 (the header a mail client
# writes over a forwarded or replied-to message is that message's, and a time there proposes none), QUOTE_MARK,
# HEADER_LINE, WROTE and LINE_END 4 (a forward's or an original message's marker, a header line, a reply's dated
# attribution, where a line ends in text or HTML), _quoted_headers_out 19 (its line and docstring 2; the lines as the
# text shows them, in plain text or HTML, 4; each run of header lines, blank lines read past, 4; a run under a marker or
# a rule, or with a sender and a dated Date or Sent, cut, 6; a dated attribution, wrapped or not, cut, 2; the words
# without them, 1), and 4 blank lines; _time_without_calendar keeps its line (a time is looked for there only in a text
# that names one).
# Then each 2 more, in guards._quoted_headers_out: each line kept with its quote marks 1, and a run whose every line is
# behind them 1, since a header block counts only with a sender and a dated Date or Sent, under a mark, a rule or quote
# marks (a block of its own with no mark, or a slot's From and To under a rule, still names its time); the section's
# comment keeps its lines.
# Then the plugin 15 more, for the inbox engine's TLS under `python3 -s` (an operations seat, 2026-11-18: every IMAP
# connection failed CERTIFICATE_VERIFY_FAILED, certifi being in the user's own site folder). _lib.py 29 more:
# SYSTEM_CA_FILES 1 and its 2 blank lines; _root_owned 15 (its line and docstring 3, the real path of a regular file 3,
# each folder up to the root owned by root and unwritable 9) and 2 blank lines; _ca_file 12 (its line and docstring 5,
# certifi's bundle where it is importable 6, the first of those and the system's that no agent can change 1) and 2 blank
# lines; _ssl_context 6 fewer (its docstring 3 fewer, the choice moved to _ca_file 3 fewer); connect 1 more (its error
# names the bundles it looked for and the one it found). icloud_census.py 14 fewer: its docstring 1 more (the connection
# is _lib.connect's, which verifies), main 15 fewer (its own unverified connection and login loop go for connect).
# Then core and plugin each 1 more, in install.STABLE_SKILL_SCRIPTS (the runtime carries synthesis-slack-sync, so the
# rituals' Slack step runs its workspace map, preflight and thread checker from the runtime as every other ritual
# script runs: 2026-11-18, a seat's `python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/...` named scripts
# that were not there and waited). And the plugin 1 more, in thread_checker.py: its usage line, which names the
# runtime's copy, takes two lines.
# BACKLOG A12 (a seat's `python3 -c` line handed a JSON argument of 3,000 slashes, and the guard failed on
# RecursionError), each 27 more, all in guards.py: GLOB_PARTS 1 and its 2 blank lines and _globbed's docstring 2 more (a
# pattern of more parts than any protected folder lies deep is read as written, as glob recurses once a part; its
# condition keeps its line); _check 2 more (the call's `deep` slot, and the dispatch handing _one_code its too-deep
# wait); _one_code 5 more (its docstring 1; a check that recurses is said by that wait 4; a wait said twice is said
# once, in the line that adds it); _too_deep 13 (its line and docstring 4; the line's grant spent, or its wait filed and
# said, once a call, 8; the answer 1) and its 2 blank lines.
# 5.25.1, BACKLOG A11 (a mid-day sync could not be recorded: `record --direction` took day-start, day-end and
# weekly-review, and the worker contract records each run by its run type, `midday` among them): the plugin 6 more,
# all in the rituals' ritual_state.py. DIRECTIONS' comment 5 (a sync records as `midday`, a later one that day too;
# the checks that hold its record and why, the prompts left to the close; no view counts a sync as opening or closing
# a workday) and row 1 (`last_midday`, the newest sync, in the row `last` and `summary` list). The direction itself,
# the docstring and the refusal that say what a record's day is keep their lines. The core none: its readers count
# only a day-start as opening a workday and only a day-end as closing one; any record, a sync's too, ends a quiet.
# Then each 1 more, in synthesis/rituals.py: last's docstring (of two records tied to the second, the one read later,
# so a correction appended after a close wins, as day-end.md says; it reads the records in reverse in the same line).
# Then the plugin 6 more, all in the rituals' ritual_workers.py, for the desk's coverage line, which read a day's first
# mid-day run alone: the import of re 1, MIDDAY_RUN 1 and its comment 1 (decay_sweep's pattern for a later run that day,
# copied, since the sweep imports synthesis.rituals, which the chief-of-staff collection does not carry; a test holds
# the two equal), and coverage 3 more (each `midday-N` filed that day, folded after the first in the order of its N; the
# worker's folder named once).
# Then each 32 more, all in guards.py, for review round 1 of 5.25.1 (a write through a file pattern and a link the agent
# made in its own folder reached approvals/ and the runtime's code with no code). _globbed 28 more: its docstring 3 more
# (the shell's expansion part by part, through any link, with no recursion, and the line that waits past the cap), and
# its body 25 more: 27 new lines for glob's call and its import (the pattern's parts and the first folder 2, each part
# and what it is 2, a literal part where it is there 2, a pattern's folders read one at a time with the cap and the
# deadline 5, `**` as every folder below 1, each folder's names read and matched with a leading dot kept apart 8, the
# cap on what it names 3, what the part found 3, the answer 1), its try and re.error's two lines kept. GLOB_NAMES and
# GLOB_FOLDERS take GLOB_PARTS's line. _check 5 more: the pattern past the cap made a wait of its own 3,
# and the too-deep wait handed its reason and its hint 2 (the call's `unmatched` slot rides the `deep` slot's line).
# _unread_line 1 fewer than the _too_deep it replaces (its docstring 1 more; the wait's words, now the caller's reason
# and hint, 2 fewer). _shell_writes, which names what a pattern target matches, and _self_grant, whose write targets
# are read so, keep their lines.
# BACKLOG A13 (5.25.2; the installed 5.25.0 guard held `plutil -p` of a launch agent, piped to grep, as a change of a
# harness's own settings, and `defaults read` of it the same way), each 39 more, all in guards.py: the section's comment
# 4 (each form run on a copy and read in plutil's help and manual: what -type, -extract and -convert write) and its 2
# blank lines; PLISTS, PLIST_TAKES and PLIST_WRITES 3 (the two programs, plutil's options that take words and how many,
# what a pattern may become) and 2 blank lines; _plist_reads 28 (its line and docstring 6; the program's name 1; any
# other program, or a word the shell may still make an option (a substitution, a pattern that may name one), 3;
# defaults' read and read-type after its own options 6; plutil's options read in order up to `--`, each known with the
# words it takes, its command options and -o's words kept, 11; the answer 1). _trusted, _named, _unread, _self_grant
# (fills and stood) and _settings_hold keep their lines (a script under either name judged as the script; a form that
# only prints handed nothing, named by no reading, filling no folder and standing anywhere a reader does; the hold names
# plutil -p), and so do the docstrings of _named and _unread.
# Then each 9 more, all in guards.py, for review round 1 of 5.25.2 (bash, macOS /bin/sh and zsh expand a word that begins
# `~-`, `~+` or `~N` from OLDPWD, PWD or the folder stack, which the guard never read: `OLDPWD=-convert; plutil ~- xml1
# <agent>` rewrote a launch agent, and `OLDPWD=-o; sort ~- <protected>/x <file>` wrote on main too). STACKED 1 (those
# forms; _lex marks each such word with a `$`, the guard's spelling of a value it cannot read, in the line that emits
# its words); _landing 5 (its docstring 2: such a word may be any option or a target joined to one, so where a program's
# words decide what it writes every operand may change throughout, and for find the folder it stands in; the operands
# with find's folder 1, the rule 1, the answer 1); _unread 2 (a program run from a folder it cannot read is known by no
# name: the rule 1, the answer 1); _plist_reads 1 (its docstring names those words and the program's own; its rule reads
# the program's word in its line).
# BACKLOG A16 (the release tool runs from the running runtime, so a release that added a skill to what the runtime
# carries listed, staged and installed it by the running runtime's own list: 5.25.1's runtime came up without
# synthesis-slack-sync), core 39 more and plugin 43. install.py 36: the import of ast 1; carried_in 22 (its line and
# docstring 5: the plugin's own install.py, read as data and never run, bound once at the top to a literal tuple of
# distinct skill folder names; the parse and its refusal 4; every store of the name and the one top-level binding 2;
# the literal read 4; the check and its refusal 4; the answer 1; two blank lines); carried 7 (its line and docstring 3,
# the file read 2, two blank lines); _stable_skill_files 1 (its docstring names `carried`, which its loop now reads);
# takes 1 (its docstring names the skills it is given; `names` replaces the list in its rule); _spend_release 4 (the
# skills the tag's committed install.py declares, and no spend where it says none). doctor.py 3: check_package's hash
# in a try that fails the plugin whose install.py says no readable list. release.py 4: runtime_listing's docstring 2
# (the commit's own declaration, read from the same tree; none for a commit with no runtime package, refused for an
# unreadable one), the declaration read by its blob from that tree 1 and its names 2, and its walk one line fewer (it
# builds the tree, which the answer filters).
# BACKLOG D5 (the two-Mac check, 2026-11-18: one config serves every Mac, and a second Mac that held some of the
# workspaces failed every sessions sync, and so every handoff, for each workspace it does not hold), each 21 more, in
# synthesis/. sessions.py 17: held 8 (its line and docstring 4; a folder of the workspace in the archive or a ritual
# record of it in this Mac's log, and a log that cannot be read counting as one, 4) and its 2 blank lines;
# _sync_workspace 1 (a repo not cloned fails the sync only while the workspace is held, and is otherwise passed over in
# a line of its own); _ritual_history 8 fewer (its reading of this Mac's log moved out); _own_records 12 (its line and
# docstring 2, the import 1, the log and its list 1, the loop that keeps this Mac's records of the workspace 7, the
# answer 1) and its 2 blank lines. doctor.py 4, in check_sessions_repos: its docstring 1, the import 1, and the
# information line for a workspace not held, in place of the warning, 2.
# Then core 2 and plugin 8, for the same check's second finding (two Macs that close one workspace on one day read the
# same in `ritual_state.py query summary` whether or not the other Mac's record had arrived). synthesis/rituals.py 2, in
# read: its docstring 1 (the host each record carries, none for this Mac's log), and the line read into a name and
# given its host 1; this Mac's log named once keeps its lines. The rituals' ritual_state.py 6: row 2 (each Mac's
# day-end closes of the workspace 1, the newest of each 1), cmd_query 4 (this Mac's host in the summary and the last
# view 1, and the closes by host under a row once another Mac's close is read 3).
# BACKLOG C3 (roadmap FUTURE-01, which the principal ruled to build on 2026-11-18: one read-only review of every
# workspace's repositories, projects, claims, scheduled jobs and installed state, ending in an exact repair plan whose
# steps run only on his word), each 593 more. It is the core's because no skill's script may load both the strand scan
# (chief of staff) and the context doctor (core) by the collections' rule 3, while the runtime carries both beside
# synthesis/; the rituals' references/machine-review.md says so. synthesis/review.py 573, a module the CLI loads only for
# `review` and no hook imports: its docstring 9 and imports 16; SEVERITY, AREAS and WHO 3 (the three severities worst
# first, the six areas in the order findings print, who may run a step), READ 2 (what was read, counted, each with its
# one's name), SKILLS 1 (the release's own folder of the two scripts it loads), the three launch agents' labels 1, DORMANT
# 1 (the declared repositories onboarding does not clone), COMMIT 1 and LIVE 1 (the plan's commit message, its message to
# a live seat), APPROVE 2 (a harness's hook approval, the principal's own), AGENT_FIXES 3 (the doctor's lines an agent
# works through, each with its instruction), NOT_RUN 12 (each doctor check not run here, with why: a test holds every
# check to there or to a call) and NOT_SAID 3 (the sentence the header says them in). _Report 34: its line and docstring
# 2, its findings, steps and counts 2, add 3, doctor 7 (its line and docstring 3, counted 1, a line that fails or warns
# with its fix, unknown where it could not tell, 3), done 16 (its line and docstring 3, the rank 1, the order and the ids
# 2, the plan in the order of what each step fixes, one command said once with every finding it fixes, 6, the counts and
# the exit code, 2 for anything unknown and 1 for a failure, 2, the report 2), and its 4 blank lines. _arg 5 (its line
# and docstring 2, the path under the home folder 2, `~` where the rest needs no quotes, else quoted whole, 1), _runtime 4
# (its line and docstring 2, a carried script's command, the runtime's copy, Python with -s, 2), _version 2 (the runtime's
# release, else this code's) and _reinstall 3 (its line and docstring 2, the release launcher's install of it, which the
# guard lets run with no code, 1). _fix 23: its line and docstring 5, the line's name and words, the home and the setup's
# command 2, a newer release named 1, then two lines each for the runtime's parts reinstalled, the newer release
# installed, transcripts copied, the export's schedule and a harness's settings by the onboarding setup (which waits for
# the code), a sessions repo synced and a list the agent works through, and the rest the principal's 1. _load 12 (its line
# and docstring 2, bytecode off 1, the path and the spec 2, registered while it loads, as a dataclass needs, 1, loaded and
# taken out again where it fails 5, the module 1); _programs 7 (its line and docstring 4, the import 1, the guard's own
# reader asked for each subcommand, the repository's own scope kept, 2); _present 5 (its line and docstring 2, the
# doctor's own variable, else PATH and each install location, 2, found and never run 1); _covers 6 (its line and
# docstring 3, the uncommitted files 1, an untracked folder as what is beneath it, else the whole repository, 1, covered
# 1); _claimed 4 (its line and docstring 2, a folder by its path, else as held, 2). installed 34: its line and docstring
# 3, the imports 1, the runtime's, config's, board's and approvals' checks 1, the launchers and the pinned interpreter
# where the hook is there 2, home paths, outbox, teardown and sandbox 2, machine security 1, the prompt check, from the
# rituals' config or why it cannot be read, 4, with a readable config the sessions repos, packets and browser accounts 3
# and the PR gate and temporary addresses where configured 2, Codex's own config read as the doctor reads it and its five
# checks 8, Claude Code's transcripts' setting 2, the latest release with --fetch 2, each line said, a check with nothing
# to say left out, 2, the approvals 1. _approvals 19: its line and docstring 4, the doctor's note read 1, each harness
# whose approval it notes, where it is here, 4, one this release looked at within a day whose guard was not running, a
# failure with the principal's approval as its step, 6, else unknown with the doctor to run 4. schedules 24: its line and
# docstring 4, macOS only 2, the launch agents' folder, the export's records and the setup's command 2, the com.synthesis
# agents listed and counted 2, the export's and the fetch's doctor checks 3, each other agent's programs, the ones gone,
# whether launchd holds it and what is wrong 6, its own setup, or the principal's for a name no public setup writes, 3,
# said 2. workspaces 30: its line and docstring 3, the imports 3, each workspace folder 2, its declared list read, link
# or file, with what is dormant left out, or unknown with the principal's step where it cannot be read, 8, its clones and
# declarations kept and counted 2, the rituals' config's workspaces with no folder here 4, each said with the principal's
# step 4, the doctor's adapter and temporary-work checks 3, the answer 1. repositories 28: its line and docstring 4, the
# import 1, each clone found and each declared repository once by its real path, a declared clone read wherever it lies,
# 4, their order and git's subcommands (the guard's own list for the strand scan, and fetch with --fetch) 1, a blank line
# 1, one read: none for a declared repository with no clone 4, the guard's reader first and the strand scan's check after
# 3, what cannot be read never read as fine 2; side by side 2, the live and quiet seats with this session's own left out
# 2, each said 2, counted 1, the answer 1. _repository 56: its line and docstring 3, the path as a command takes it and
# as said 2, a declared repository with no clone, a clone of its origin or the principal's step, 6, one whose own
# configuration names a program or cannot be told, unknown with the principal's step, 8, the state and nothing for one
# that is level 3, the uncommitted files counted 2, unreachable with why and the principal's step for a fetch or a read 5,
# a detached HEAD 3, the uncommitted files said and committed 4, each branch: one with no upstream 6, ahead, behind or
# diverged said 3, the commit counted 1, the push, the fast-forward or the principal's rebase or merge 3; the seats whose
# claims cover its work 2, said 2, a live seat's work its message alone 2, the finding 1. _onto_branch 10 (its line and
# docstring 2, the branches that point at HEAD 4, back onto the one 2, else the principal's choice 2) and _upstream 17 (its
# line and docstring 3, the remotes 5, origin first 1, with none the principal's remote 3, the remote's branch of that
# name, else a first push, 4, the upstream set 1). claims 15: its line and docstring 4, the import and the time 2, each
# quiet seat with claims and no live wait 3, the uncommitted work under its claims 1, said with the take-over 5. projects
# 61: its line and docstring 4, the import and the script 2, the context doctor loaded, unknown where it cannot be, 6, its
# knowledge roots, unknown where they cannot be read, 5, the command, the day and git's subcommands (the guard's own list
# for the context doctor) 2, a blank line 1, one root's audit: none without projects/ 3, the guard's reader first and the
# doctor's own audit after 4, what cannot be read 2; side by side 2, the repositories read 1, each root 2, a configured
# root not here 6, one that cannot be read, unknown, 4, its audits counted 2, each project with defects, with the remedies
# its --project lists, 6, the projects with warnings only, counted by check, 5, the index's and the push's findings, not
# said twice where its repository is read with the rest, 4. review 27: its line and docstring 2, the time, the home and
# the report 1, the config, unknown with the principal's step where it cannot be read, 7, the installed side 1, the
# board's sessions counted 2, the schedules 1, the repositories read 1, with a readable config the strand scan loaded,
# unknown where it cannot be, 7, the workspaces, the repositories and the projects 3, the claims 1, the report 1. render
# 16 (its line and docstring 2, what was read and the counts 2, the first line and the line of what is not run 2, each
# severity's findings 4, the plan with its head and its last line 5, joined 1) and main 12 (its line 1, the parser and
# its two options 6, parsed 1, bytecode off 1, the review 1, printed 1, the exit code 1). And the 6 section headings and
# the 58 blank lines. cli.py 10: cmd_review 3 (its line, the import, the review with the two options handed on) and its 2
# blank lines, and the parser 5 (the command and its help 2, --json 1, --fetch 1, its function 1). wait.py 10: held 15
# (live's old body 14, with its docstring 1 more: it reads only, and lists in `over` each record that is over, where the
# old else removed it), its 2 blank lines, and live 7 (its line and docstring 2, held asked with the list 2, each record
# that is over removed 2, the answer 1). The plugin none more: the strand scan's git runs with GIT_OPTIONAL_LOCKS=0 in the
# lines it had, so `git status` never rewrites an index.
# Then each 161 more, for review round 1 of C3 (each git step classed by the guard's own deciders; every uncommitted
# path read and the commit naming its paths; what could not be read said as unknown, never as fine). synthesis/review.py
# 146 more: the import of contextlib 1, NAMED 1 (the most paths one commit in the plan names). _Report 12 more: doctor 1
# fewer (the doctor's own status, `unknown` among them, where two lines matched a detail's words), guard 9 (its line and
# docstring 3, what read() answers 2, where it raises an unknown finding for its area with the principal's step 3, the
# default 1) and its blank line, done 3 more (each git step classed, with no git reaching another repository, 3). _held
# 17 (its line and docstring 4, the import 1, the home and the gate's setting 1, a deploy the guard's own _targets names
# 2, the line as its _parse reads it 1, each push its _push finds, with where it runs, 2, none, or no gate, 2, a gate of
# another shape holding every push 2, the gate's rules 1, any push its _gated_push holds 1) and _offline 13 (its
# decorator and line 2, its docstring 5, the environment copied 1, git's protocols named as none it has 1, the body 2,
# the environment back whole 2): the deciders record no request, and no git they start reaches a remote, one at a local
# path included, or runs the `uploadpack` a repository's own configuration names; a remote they would ask holds the
# push. _gitdir 15 (its line and docstring 2, a folder 2, a dangling link 2, an entry neither a folder nor a file, a
# pipe among them, never opened 2, a file's `gitdir:` line, or why it cannot be read, 4, a file naming none 2, the
# folder it names there or not 1) and _discovered 6 (its line and docstring 4, a row for each folder one or two down
# with a `.git` of any kind 2): a worktree is read, and a `.git` git cannot read is unknown, its reader never waiting.
# _split 4 (its line and docstring 2, a subtree 1, its parts 1) and _covered 7 in place of _covers' 6 (its line and
# docstring 3, the claims that reach the repository at all 1, none of them, or no path, 2, the paths they cover, an
# untracked folder as all beneath it, 1): each claim split once, and one outside the repository compared with none of
# its paths. _sessions 16 (its line and docstring 3, the folder and the lists 1, each session file 1, parsed as the
# board parses one 2, else counted with why 2, the count 1, an unknown finding for the files dropped, with the
# principal's step, 5, the sessions 1). installed 7 more, each check named and run through guard on its own, so one that
# raises costs only its own line: the loop 2 more (each answer through guard, a list of lines or one), the names 3 more
# (a line more for the first four, for home paths to the prompt check, for the sessions repos to browser accounts and
# for the PR gate with its screened git, a line fewer for the latest release), the prompt check and Codex's config as
# functions of their own none (prompts' def 1 more, codex's def in place of its two lines 1 fewer), and their 2 blank
# lines. _screened 6 (its line and docstring 3, the checkout's own git configuration asked of the guard's reader for
# `log` and `symbolic-ref`, no git run where it names a program, 2, else run 1). workspaces 1 more: a declaration of
# another shape unknown too (the error's type named, the step on a third line); each workspace's checkouts, found
# through guard, keep their line. repositories 10 more: its docstring 1 more, a `.git` git cannot read, found or
# declared, said by its one read and never cloned over 3 more, every uncommitted path read where the scan lists any
# (git's -z status, each by its own name, an untracked folder as one) 4 more, the seats' claims split once 1 more, each
# repository's findings through guard 1 more. _repository 11 more: its docstring 2 more, a `.git` git cannot read
# unknown with the principal's step 4, the paths, the live seats whose claims cover them, the paths they hold as a set
# and the paths none covers, in place of the count, 2 more, the untracked folders among the paths counted 1 more, the
# commit naming each of those paths after `--`, up to NAMED, 1 more, and the steps it joins 1 more, past NAMED the
# principal's choice of what is work 2, and the seats asked, with the commit, that choice and their messages alone, 2
# fewer (the holders' two lists become the asked list). claims 1 more (each quiet seat's claims split once). projects 26
# fewer and _root 30 (its line and docstring 2, and projects' 28 lines for one root, each `continue` a `return`), so a
# root that raises costs only itself. main 4 more (the review in a try, and what raises there said on stderr with exit
# 2, the last resort). review none (its docstring 1 more; the installed side, the board's sessions and the schedules
# through guard in a line fewer; the other four areas through guard in their lines). And 16 blank lines.
# synthesis/doctor.py 10 more, for an explicit `unknown` status where a check could not tell, in place of a warning
# whose words the review matched: the twelve lines that could not tell (the prompt check, a plugin, Codex's nested
# hooks, Claude Code's fail closed, Muse's approval, Codex's catalog twice, the teardown, the outbox, the latest
# release, machine security and the judge), check_interpreter (a launcher's Python that does not answer, its message
# named on the line before the return), and the summary and report, which count it and order it after failures, keep
# their lines; check_unsaved 1 more (unknown where a repository could not be read), check_security 2 more (its docstring
# 1, a setting that cannot be told marked so 1; a line all of whose problems could not be told is unknown), and
# check_pr_gate 7 more (its docstring 1, the checkouts whose git did not run and a blank line 2, each marked 1, a
# default branch that could not be read said as untold 3; untold makes the line unknown in its lines).
# synthesis/board.py 5 more: split_overlap 8 (its line and docstring 2, overlaps' body 6), overlaps 5 fewer (that body
# called with the two claims split), and 2 blank lines. The plugin none more: the directory package's list of the
# runtime's commands names `review` in its line.
# Then each 25 more, all in synthesis/review.py, for the integration check of C3 before its last review round (on the
# principal's Mac, 86 of the 130 checkouts on a branch with no upstream held commits a remote already had, a worktree
# whose pull request merged, and each was a failure with a push in the plan). repositories 3 (each finding's answer
# kept, and one warning for every checkout whose one condition that is, naming five, with no step, in place of the
# loop's 3 lines); _repository 11 (its docstring 1: such a checkout returns its path and branch; what is lost, set for
# an unreadable repository or a detached HEAD, 1; the holder asked for a branch with no upstream 1, and a held branch
# said and kept with no step 4; a branch no remote holds marks the finding lost 1; the checkout with nothing else
# returned 2, and the answer for the rest 1); _holder 11 (its line and docstring 3, the remote-tracking branches that
# contain the branch, eight at most, 3, none where git cannot tell 2, the first that is no remote's HEAD 1, two blank
# lines). The failure turns on `lost`, the warning's line on what is left.
# 5.26.1 adds 115 to both, for two board reports of 2026-11-18 (BACKLOG A14 and A15). synthesis/guards.py 106 more. A15,
# 2 fewer: a config's tool globs match a tool as every harness names it (Codex writes each character of an MCP server's
# name that is no letter, digit or `_` as `_`): is_send_tool none (the import in place of the patterns line),
# message_problems 3 fewer (breaks_ok, plain_ok and the signature's exemption each a line shorter through sends.matches),
# _reads_calendar 1 more (the import). A14, 108 more: a send, an upload, a document edit or a form save made through
# computer use waits for a code that names it, and Codex's computer-use REPL is computer use. The constants 28: their two
# comments 9, UPLOADS 1, SAVES 2, EDITS 4, DOES 1, REPL_TOOLS and CUA 1, REPL_ACTS 3, REPL_KINDS 4, REPL_OUTSIDE 1,
# REPL_REQUESTS 1, UNWRITTEN 1. desktop_tool 1 (the REPL's name on a server named for computer use). _desktop_actions 3
# (the REPL's branch 2, the kinds line split for paste, upload and request 1). _repl_unread 6 (its line and docstring 3,
# what cannot be read with `import()` read as a module 1, a module or the process 1, the answer 1) and _repl_items 30 (its
# line and docstring 5, the program and its title 2, each verb and its kind 3, the words and what is not written out 2, a
# navigate to a javascript: address 3, words typed or set 2, a key 2, a file set or a page script 2, a click with the
# control its locator names 6, a request that may write 2, the answer 1), with their 4 blank lines. check_desktop 29: the
# refusal of a program the guard cannot read 5, the hold of one past the REPL's API 10, 7 more where it says what goes
# (11 lines in place of 4: what an action that sends nothing changes, with its blank line, 5, each action's kind and words
# 2, the kinds and what is said 1, the form's send 2, unplaced 1), the refusal of words a send does not write out 3, a
# window that covers only sends 1, and the hold's words by kind 3 more (`sent` 1, its sentences 7 in place of 5).
# _osa_code 7: a JavaScript string's escapes read as they run. synthesis/sends.py 9: matches 7 (its line and docstring 4,
# the plain spelling 1, the match in either spelling 2) and its 2 blank lines; says reads its globs through it in its lines.
# Then each 48 more, all in synthesis/guards.py, for A14's uploads through the dedicated tools, by kind. The comment 3,
# UPLOAD_WORDS 1, UPLOAD_REPORTS 1, and upload_tool 9 (its line and docstring 4, the import 1, the name's words 1, where
# `upload` or `attach` stands 1, no reading verb before it and no report after it, or set_input_files, 2), with its 2
# blank lines. desktop_tool 2 (Claude in Chrome's and the pane's upload tools as computer-use uploads). _browser_item 3
# (its docstring 1, an upload step as an upload of the files or the image it names 2). check_desktop 1 (an upload said by
# its files, its words line split in two). driven_tool 2 (a driven browser's upload by kind; its docstring rewrapped in
# its lines), and DRIVEN none (file_upload out of its reads). _driven_steps 3 (the files an upload names, none when it
# cancels the chooser). _sends none (the clause on its return line) and _hands_over 12 (its line and docstring 4, the
# import 1, the Drive tool's key and its value 2, a file_path or a file:// fileUrl, one that cannot be parsed judged as
# named, 4, or an upload tool that is no browser's 1), with its 2 blank lines. _judged_send 7 (whether it uploads, what it
# hands over and where, 2 more; the upload's own hold 5). check_upload none (its docstring in its lines). synthesis/sends.py none: the
# batch's rule names a driven browser's tool in its line.
# Then each 3 more, all in synthesis/review.py, for the review run as released on the principal's Mac (11 of the 23
# detached checkouts it failed sat at a commit a remote-tracking branch already holds). repositories 1 (the shared
# warning names a detached HEAD beside a branch with no upstream, its sentence one line longer); _repository 2 (a
# detached HEAD asks the holder: the question 1 and the said line kept, the held checkout kept for the shared warning 1,
# the step only where nothing holds it 1, in place of the two lines it had; `landed` set with the finding's other names,
# so `lost` keeps one line and loses none for a held detached HEAD); _holder's docstring and its query keep their lines,
# taking a ref (a branch's, or HEAD) where it took a branch name.
# Then each 52 more, for review round 1 of 5.26.1 (what an honest agent hits in the REPL, and cheap exact fixes).
# synthesis/guards.py 50. The constants 6: SAVED_HERE 2 (a download, a screenshot, an export or the REPL's own state
# saved here), LEADING_ROUTINE 1, REPL_OUTSIDE 3 more (4 in place of 1: global, a member that reaches the process or a
# module loader, a module's file and process methods); REPL_ACTS and REPL_KINDS take evaluateAll, waitForFunction and
# setContent in their lines. _publishes 1 (its docstring; a REPL title's routine word only where it leads, in its lines).
# _repl_unread 3 (its docstring 1, eval, Function or constructor named anywhere 1, the answer over two lines 1).
# _repl_label 13 (its line and docstring 3, the literal 1, getBy names 1, their texts and a filter's hasText 1, the text
# found 2, a selector given to locator() or the click 2, its aria-label, has-text, text or name 2, the answer 1), with its
# 2 blank lines. _repl_items 8 more (its docstring 2, a title that waits for a download 2, no words typed skipped 2 with
# its kind read after the words in a line moved, the click's statement over lines and a name bound in the call 2 more,
# 7 lines in place of 5; the title's own click where no action shows on its return line). UNREAD_FORMS none (eval's
# lookbehind). check_desktop 2 (changes 1 more: the routine word for a REPL title and the save kept here; the unwritten
# refusal 1 more, only where the call sends by another sign; the scan of typed words, only in a call that sends, and
# goes' leading routine in their lines). _osa_code none (octal escapes in the escape's two lines). _driven_steps 2 (a
# drop's paths an upload 1, the server's own code read with the REPL's reader for uploads and named controls 1).
# _judged_send 5 (a file named by reference, its bytes bound as an attachment's, or refused unread: the loop 1, the hash
# in a try 3, the refusal 1; the hold names the references in its line). _hands_over none (a reference in its return
# line) and _file_refs 3 with FILE_REF 1 and their 4 blank lines. synthesis/sends.py 2: matches 2 more (its docstring 2
# more; the tool's two spellings, each glob as written, in the 3 lines that rewrote the glob).
# Then each 14 more, all in synthesis/rituals.py, for a workspace's own ritual settings carried by git (the principal's
# question of 2026-11-19: synthesis is for Windows, Linux and Mac in any mix, and iCloud is Mac-only): workspace_files 5
# (its line, docstring 3, the files that are there 1) with its 2 blank lines; config 7 more (the loop over the files 1,
# each read in place of the machine's entry in a try 2, the refusal that names it 2, one not an object 2); the doctor
# and the review read the files' home paths in their lines. The plugin 3 more in skills/synthesis-onboarding/scripts/
# workspace.py: link_workspace links each config file of the knowledge repository's .agents/ on a new machine, not
# repos.yaml alone (its docstring 2 more, the loop over the files 1 more, each link named in repos.yaml's lines).
# Then each 87 more, for three of the principal's asks of 2026-11-19. synthesis/approvals.py 67: a code he types
# into a Codex question card's answer counts (his direction through the operations seat): the module's docstring 1 (what
# a card's reply counts as); CARD's comment 5 with its three constants 3 and 2 blank lines; card_answers 21 (the client's
# block read as one JSON list, each item's asking call, place and answer, any other shape none), _offered 14 (the options
# the asking call offered, read back from the record's end), card_codes 15 (a code from an answer the record shows asked,
# none of whose options carries it, read once per prompt and record), each with its 2 blank lines; grant_from_prompt and
# showing read card answers in their lines. synthesis/guards.py 13: a Drive call that makes or copies a file waits by
# where it lands, not by where its bytes come from (his question why an import asked a code): DRIVE_PLACES 2 with its
# comment 5 and 2 blank lines; _hands_over 4 more (the tool's name once, the destination in 3). synthesis/hook.py 5: the
# prompt hook's note for a pending code in a card's answer that did not count (the codes in answers 1, the note's other
# wording 4); the record named once and the typed codes with the card's in their lines. synthesis/sends.py 2: a batch
# entry the send path never spends (a forward's attachments, a url, a path) is refused as the batch is prepared, its
# reason in 2 lines of _entry_problem's conditional (the operations seat's report of 2026-11-19, 09:35).
# Then each 28 more, for review round 1 of 5.27.1 (one grant from text the principal did not type, three holes an honest
# agent hits). synthesis/approvals.py 7: CARD's comment 2 more (a reply counts alone, and in the record only as its
# client's message); card_answers 1 more (the whole text one block, in place of the first and last tag); card_codes 1
# more (a code as typed in the raw block); showing 3 more (the record parsed once, its item's client id, both in the
# try); _offered's options not a list counts as carrying everything, in its 2 lines. synthesis/guards.py 6:
# DRIVE_PLACES 1 more line (create_doc, create_spreadsheet, export_doc_to_pdf, create_drive_folder); DRIVE_PARENTS 1
# with its comment 3 (the Google Drive connector's create_file, update_file and copy_file, each by a key of its own
# schema); _hands_over 1 more (a copy with no folder lands beside its original); _fetches' named keys in its line.
# synthesis/sends.py 15: _entry_problem 2 more (a file named by reference refused as the batch is prepared);
# _unspendable 11 (its line, docstring 2, the import, the settings read in a try 4, the problems and the meeting on
# today 1, the answer 2) with its 2 blank lines.
# Then each 7 more, all in synthesis/sends.py: the entries are judged as a batch is read from its file, not each time a
# stored batch is listed or opened, since the words' check files a request for an address that can change (the full
# suite's writers test): read_batch 5 more (the batch named, the loop over its entries, the problem, its refusal, the
# return); _unspendable 2 more (its docstring 1, the settings without the address rule, whose own code is asked as the
# call goes, 1); sends' read_batch and _unspendable join guards.SYNTHESIS_WRITES in its two lines.
# Then each 1 more, in synthesis/guards.py, for review round 2 of 5.27.1 (finding A, what an honest agent hits): message_problems
# reads a Drive file's content as a document's own lines, its breaks_ok over 2 lines; _hands_over's empty-key fix in its line.
# Then the plugin 27 more, all in synthesis-slack-sync's preflight.py, for 5.28.0 (BACKLOG A21: on 2026-11-19 a connector's
# `from:me` returned another person's message as the principal's newest): the module docstring's principal_user_id
# bullet 6; `import re` 1; MEMBER_ID with its comment 1 and its 2 blank lines; principal() 10 (its line, docstring 2,
# the value read 1, none declared 2, the strip 1, the member-id check 2, the return 1) with its 2 blank lines;
# render_table's principal line 2; main's read of it 1; main's end 2 more (the missing principal's message over 2
# lines, and one return for both causes in place of two returns).
# Then each 2 more, and the plugin 1 more besides, for 5.28.1 (the ritual reader's test isolation: C7's reader of
# 5.27.1 read the real home's ~/workspaces whatever a machine or a test set, so six ritual tests failed on a Mac that
# keeps a workspace's own settings, none on CI's runners): synthesis/rituals.py's workspace_files 2 more (its docstring
# names the root, and the root read from SYNTHESIS_WORKSPACES, as the guard reads it, else ~/workspaces); the root
# conftest.py 1 (its autouse fixture sets that root to an empty folder beside the synthesis home, for every test).
# Then each 3 more for 5.28.2 (the operations seat, 2026-11-20: a workspace's own critical_words, written into its
# settings file on the principal's approval, were never read, since the deadline sweep read the word lists only at
# the top of config.json): synthesis/rituals.py's config() refuses a word list left at the top, naming where it goes
# (the check with its comment 1, the message over 2 lines). decay_sweep.py's collect() reads both lists from the
# workspace's settings in the same 2 lines it read them from the top in.
# Then the plugin 428 more, all in synthesis-daily-rituals' new meeting_briefs.py, for BACKLOG A24 (the principal's
# request of 2026-11-20, relayed by the operations seat: same-day meeting briefs a required step of the day-start);
# the core is as it was. judge 75 (the preferences' zone, addresses, hold title and markers, each a list of strings
# and no marker a plain word, as slot_check.py holds; the read's window, calendars and entries checked, nothing judged
# on one it cannot read; the principal known by a self mark or an address, or the read refused; each meeting put in
# its group, a brief with the principal's part, the agenda and the links; the packs no meeting to brief has, each with
# why; the first still to brief), report 41 (the first line, each gap, each brief with its agenda and links, the lines
# apart and the counts), read_events 34 (today's entries, one meeting however many calendars carry it, the principal's
# answers over every copy), assign 29 (a pack by its Event line, then by title or file name at the same start, then at
# another, which says it moved; a new brief's path never over a file there), main 28 (the preferences read only where
# they are or are named, the read, the text or the JSON, the exit code), the constants 28, the docstring with its
# first line 28, packs_of 25 (the day's packs by file name, a pack that cannot be read refused), classify 23,
# agenda_of 19, moment 16 (a fraction of a second Python 3.9 cannot read taken off), the imports 13, combine 12,
# links_of 11 (the ways into the call left out), the closing guard 11 (a refusal is exit 2 and one line, never a
# traceback), is_hold 7, mine 7, plain 6, slug 5, stop 4, norm 4 and the bytecode line 2, each with the blank lines
# after it.
# Then each 213 more, and the plugin 1 more besides, for a seat signed in to another Claude account (C2, 2026-11-20:
# Claude Code reaches only the browsers whose extension is signed in to its own Claude account, so a workspace whose
# Chrome profile is paired with another account is worked from a Claude Code folder of its own, signed in to that one,
# and synthesis keeps that folder as it keeps ~/.claude). synthesis/guards.py 59: _seat 34 (its line, docstring 7, the
# config's Claude homes read in a try 4, the transcript read and no home configured 3, a payload that names no
# transcript 3, the session's home and each entry's owner 2, its workspace's owner 1, a listing or the seat's own
# workspace 2, the handoff 6, the refusal outside the bound workspace 5), _selection 6 (its line, docstring 3, the
# import 1, the record by home 1) and _homes 9 (its line, docstring 2, read once a call, in a try, 6), each with its 2
# blank lines; check_browser 2 more (its docstring 1, the seat judged before the workspace's rules 1; the record's
# place and the home it names in its lines); _protected_roots 1 more (each Claude home's records); _entry 1 (each
# entered call's homes its own); _env_key, _settings_map, _claude_parts, _check, SYNTHESIS_PLACES and _synthesis_reach
# take the homes in their lines. synthesis/doctor.py 85: check_hooks_on 22 (its line, docstring 5, its name 1, the
# plugin as each managed layer sets it 2, the three settings that turn hooks off 4, the PreToolUse handler 3, a fault
# 2, a layer not read 3, ok 1), claude_home_checks 21 (its line, docstring 4, the loop and the folder's name 3, its
# listing 1, a folder not there 4, its plugin 2, the plugin's own checks 4, its self-test 1, the answer 1), _layers 15
# (its line, docstring 3, the import 1, the drop-ins 1, the loop 1, each layer read 6, its place 1, the answer 1) and
# check_home_self_test 9 (its line, docstring 2, the payload 1, the run 1, ok 2, a fault 2), each with its 2 blank
# lines; run_checks 8 more (the homes read in a try 6, each one's listing started 2; the config read once, before the
# listings, in place of after them); check_claude_retention 2 more (its docstring 1, the folder named at the head of
# each line 1); run_hook and _start take an environment in their lines. synthesis/paths.py 38: claude_homes 19 (its
# line, docstring 5, the two keys read 2, a list of another shape 2, the folders and the home 1, the loop over both
# keys' values 1, its text 1, no absolute or ~/ path 2, the folder 1, ~/.claude refused 2, the answer 1) and
# claude_dirs 14 (its line, docstring 5, this process's own 1, the homes read in a try 6, the answer 1), each with its
# 2 blank lines; harness_settings 1 more (its docstring; each Claude home's settings in its lines).
# synthesis/approvals.py 11: _homes_records 7 (its line, docstring 2, read in a try 4) with its 2 blank lines;
# _account_folders 1 more (its docstring; the homes' records in its line) and remember 1 more (the homes' records).
# synthesis/sandbox.py 15: _claudes 13 (its line, docstring 5, the config read in a try 4, the variable and the default
# folder 1, each folder with its state file 2) with its 2 blank lines, in place of claude_json's 5 and its 2; _harness 2
# more (each other folder's records, settings, state and plugins), _write_area 2 more (each folder's added
# directories), _claude_settings 1 more (its docstring), _commands 1 more (each folder's plugin hooks) and codex_rules 1
# more (each folder read-only). synthesis/sessions.py 5: natives 5 more (its docstring 1; each Claude home's records,
# and a config whose homes cannot be read named as unread, in a try 4). synthesis/review.py none: each Claude home's
# transcripts line and the two new checks among NOT_RUN in their lines. The plugin 1 more in
# skills/synthesis-onboarding/scripts/setup.py: configured_ref's docstring 1 more (the marketplace read from the folder
# CLAUDE_CONFIG_DIR names, in its line).
# Then each 57 more, and the plugin 6 more besides, for review round 1 of C2 (2026-11-20). B1, which blocked: one
# value that named no folder, or a config that would not parse, dropped every other Claude folder from the guard and
# the sealed set. synthesis/paths.py 41: _named_homes 20 (its line, docstring 3, the two keys read 2, every value of
# both 2, the folders, problems and home 1, the loop 1, its text 1, its folder 1, no path 2, ~/.claude by any spelling
# or link 3, each folder kept once 2, the answer 1), keep_homes 9 (its line, docstring 2, the record written only where
# every value names a folder and it differs, in a try, 6), homes_kept 5 (its line, docstring 2, the record read 2) and
# resolved 4 (its line, docstring 2, the answer 1), each with its 2 blank lines; HOMES_KEPT 1 with its 2 blank lines;
# claude_homes 9 fewer (its reading moved to _named_homes: the rest its line, docstring 5, the problems raised 3, the
# answer 1); claude_dirs 1 more (its docstring 2 more; the config read once, the strict check, the record's folders
# joined and each folder kept once as resolved compares them in 7 lines in place of 8). synthesis/hook.py 2:
# pre_tool_use 2 more (the folders of a config read in full kept 1, the comment that says where a file tool's come
# from otherwise 1). N1: synthesis/guards.py 5: _seat 5 more (its docstring 1, the session's folder and the device a
# select asks for 1, another home's entry for that device 2, the entry the handoff names 1); check_browser hands it
# the call in its line. N2 in resolved and _named_homes, above. N4: synthesis/doctor.py 9: _seat_env 5 (its line,
# docstring 2, the environment without the variable 1, the answer 1) with its 2 blank lines; claude_home_checks 1 more
# (its docstring); run_checks 1 more (the process's own folder 1; every other one from claude_dirs, and each listing's
# environment, in their lines); run_hook and check_home_self_test take the folder's environment in their lines. The
# plugin 6 more in skills/synthesis-onboarding/scripts/setup.py: stage_sandbox (its docstring 1; nothing staged while a
# folder the config names cannot be read, in a try, 5).
# Then each 7 more, all in synthesis/paths.py, for the rest of B1 (a config that will not parse before any was read in
# full, so with no record, left a process its own folder alone): homes_unread 5 (its line, docstring 3, the config a
# call is judged under then, naming each ~/.claude* folder in the home, 1) with its 2 blank lines; the hook's
# unreadable config, and _homes' when the file cannot be read, are that config in their lines.
# Then each 4 more, all in synthesis/paths.py, for review round 2 of C2 (R2-B1: while the config could not be read,
# any ~/.claude* folder counted as a Claude home, a decoy a command made among them, whose projects link led the
# memory-notes exemption into the sealed folders): homes_unread 4 more (its docstring 2; the home read where it really
# is 1; a folder kept only where it and its projects lead where their names say, over 2 lines in place of 1).
# Then the core 54 more and the plugin 575, for the principal's ruling C8 of 2026-11-20 (pick collections of the skills
# in place of the whole set, the core skills and the guard coming with them, another collection easy to add later; no
# install of synthesis skills leaves the guard out) and one fix besides. synthesis/doctor.py 53: the core's plugin and
# marketplace named 1, and its listings beside the whole set's 1; check_plugin 2 (its docstring, and the plugin the
# line names); check_muse_approval 1 (the approval names the plugin that carries the guard); claude_entries 12 and
# codex_entries 16, each with its 2 blank lines (every synthesis plugin a listing shows, the whole set from any
# marketplace and each collection from the collections', a folder marketplace's plugin read in place), claude_entry and
# codex_entry 9 fewer (each now the whole set's entry of those); muse_entry 1 (another plugin's record is none of this
# one's); guard_entry 14 with its 2 blank lines (the whole set or the core; both, or a collection without the core, a
# fault); harness_checks 6 (each harness's guard entry, Codex's collections listing, Muse's core and its approvals);
# run_checks 2 (the core's listings started beside the others). synthesis/review.py 1: Muse's approval step names the
# core where collections are installed. The plugin 521 more beyond the core's. skills/synthesis-onboarding/scripts/
# setup.py 339: the usage line 1; SEEN 1 and muse_record 1, plugin_entry 3 (what the whole set's listing shows of the
# collections, kept); install_plugin 3 and install_muse 3, no_second_guard 8 with its 2 blank lines (the whole set never
# beside the core); codex_user_hooks 1 (the guard's plugin keys its switches); the section's header comment with its
# blank lines 11; collections_builder 7; then, each with its 2 blank lines, collections_folder 3, collections_record 2,
# _listed 2, chosen_collections 10 (an unknown name refused with every name), recorded_collections 4, collections_wanted
# 15, built_collections 21 (built and checked before anything changes), unguarded 7 (setup's own read of the guard in
# the core), place_collections 32 (written whole or not at all, the folder put back on a failed swap), _parsed 6,
# holdings 16, _marketplace 13, install_collections 48 (the core first in each harness, the whole set kept where it is,
# the line), _muse_collection_steps 15, remove_collections 17, and guard_plugin 7 beside setup_plugins; setup_plugins 17
# (the folder and the record, then each harness's collections, the Codex option against the guard's plugin); main 16
# (the option, checked first, and the build before the runtime); _uninstall 15 (the collections out, the core last, the
# runtime kept while a core stays, the folder and the record removed). workspace.py 112, for an organization's skills
# written once in ~/.agents/skills with Claude Code's entry a relative link to that copy (Muse warned once for each
# skill it found in both folders): install_org_skills 8 (its docstring 5 more; the dated backup folder 1; its loop 2
# more: each skill's two places, what an earlier setup recorded writing there and the line from the two steps below 4,
# and the copies an interrupted run left aside 10, in place of the old loop over both folders' 12; the ledger written
# only when it changed, in its line); _one_copy 17, _claude_entry 36, _remove 5, _matches 8, _keep 10 and _link 16,
# each with its 2 blank lines.
# skills/synthesis-skills-manager/scripts/build_collections.py 70, the core carrying the whole set's guard: the module
# docstring 4, the runtime's install rule imported behind the one-line refusal a script gives without it 8, the hooks'
# paths 1; described 2 (the guard sentence); guard_paths 12 and outside 4, each with its 2 blank lines; manifests 2 (the
# core's Muse hooks); sources 12 (the guard's files, their modes and the whole set's Muse hooks); build 6 (the guard
# carried verbatim in the core); verify 15 (the guard held to the whole set's bytes, its missing files named, the core's
# Muse hooks compared, a core script's reach into a carried skill's scripts allowed).
# Then the plugin 88 more, for review round 1 of C8 (2026-11-20: an organization skill's only copy removed through a
# linked skills folder; the collections built where a file tool could empty the core's hooks; the release building the
# collections with the installed runtime's earlier build, which stopped C8's own release; collections installed beside
# a disabled core; Muse's collections known by how a name starts; the runtime removed while a plugin list could not be
# read). skills/synthesis-onboarding/scripts/setup.py 38: collection_plugins 9 with its 2 blank lines (Muse's
# collections known by their five names from the collections file, the core's alone where it cannot be read;
# muse_record uses it in its line); collections_folder 2 (its docstring: the folder inside the sealed install folder);
# install_collections 6 (its docstring 1, a disabled core refused before anything installs 3, and one left disabled
# after install 2); off 6 with its 2 blank lines (the refusal, naming how each harness enables the core);
# _muse_collection_steps 5 (its docstring 1; the loop notes a collection from elsewhere in 1 line in place of its own
# 2-line refusal; one refusal after the loop names them all, the core last, 5); remove_collections 4 (a Codex
# collections listing that prints no list refused, in 5 lines in place of 1); _uninstall 2 (a harness whose plugin list
# cannot be read keeps the runtime 1, and the stopping message 1 more). workspace.py 30: _claude_entry 15 (its
# docstring 3; the link worked out from where each folder really is, in its line; the link's words and the one-folder
# test 1, setup's link standing only where it leads to the copy 1, entries that are one folder left as one copy 4,
# setup's own link that leads elsewhere or nowhere put right 6; a copy set aside removed only beside the skill's own
# copy, in its line); _link 3 (its docstring 1, a link that fails its check taken out again 1, its message 1 more);
# _same 4 and _spare 4, each with its 2 blank lines; install_org_skills's leftover copy checked by _spare in its line.
# skills/synthesis-skills-manager/scripts/build_collections.py 12: the module docstring 4 (`--tree`, its output and the
# release's use of it); the runtime's import at the top with its refusal 6 fewer, read in guard_paths instead 5 (only
# where the whole set has hooks to carry); main 9 (the `--tree` option 3, `--dry-run` 1, and the tree's line 5 more).
# release.py 8: the module docstring 1 (stage 4 builds with the clone's own script); the runtime's build no longer
# imported, 1 fewer; BUILD 1; collections 7 (its docstring 3; the clone's build_collections.py --tree run in a process
# of its own, its line read for the tree and the branch, a refusal and a failure each named, 4 more than the build run
# in this process took).
# The plugin adds 33 lines in local_messaging.py for bodyless Messages activity. The optional column list takes
# 2 lines and schema detection takes 3. The row query takes 6 lines to require mode metadata and rule out message
# content and attachments. Metadata validation takes 18 lines, including two blank lines. The read loop takes
# 4 lines to count only verified one-to-one activity in coverage.
# Then each 51 more, all in synthesis/sends.py, for BACKLOG A25 (the principal's Codex operations seat, 2026-11-20 13:39:
# Codex's code mode listed a Slack tool of its apps connector as mcp__codex_apps__slack_slack_send_message, the batch took
# that spelling and the principal granted it, and Codex's hook named the call mcp__codex_apps__slack__slack_send_message,
# so the entry went unspent): a connector entry named otherwise than the sending session's hook names the call is refused
# before any code, with the name or names that hook gives. read_batch 1 more (the sending harness, read once when an entry
# names a tool; the name's check before the words', in the problem's own line); the section's comment 5, APPS 1 and
# HOOKS 1, with their 2 blank lines; sending_harness 6 (its line, docstring 2, the import, the session's record, the
# harness that record or else the environment names); hook_names 14 (its line, docstring 4, Claude Code's names and none
# for another harness 2, the import, the name split at its server, Codex's name for it, the one name 2, the apps
# connector's rest and each name it may be 2); _unseen 15 (its line, docstring 2, the names and the hook's harness 1, no
# Claude Code or Codex session 3, what the refusal says 7, the answer 1); each function with its 2 blank lines.
# Then each 56 more, for R10 (2026-11-27: in Codex a question that named a displayed code, "Before I approve <code>, ...",
# granted its send): a code counts only from a line that is a plain approval. synthesis/approvals.py 54: the rule's
# comment 6, PLAIN 3, DOUBT 3, ENDS 1, QUOTES 1 and ITEM 1, with their 2 blank lines; typed_codes 15 more (its docstring
# 2; the lines and paragraphs found once 4, and each line judged once, at its first approve, in 11 lines in place of
# 2); _plain 6 (its line, docstring 2, a quoted line or an open quotation 2, the sentence's lead 1) and _doubted 12 (its
# line, docstring 3, the span 1, what a paragraph and the lines before its list say, read once, 3, a line that is no
# list's item 2, a list's item 2), each with its 2 blank lines. synthesis/hook.py 2: the note for a pending code that
# did not take says what a plain approval is.
# Then each 17 more, for R12 (2026-11-29: a code the principal typed into a Codex question card's answer was announced
# approved by the prompt hook and refused at the spend, whose check asked for a client id that Codex's iPhone app leaves
# off a card's answer): both hooks judge an answer by the turn it came in. synthesis/approvals.py 16: the CARD comment 4
# more and CARD_TURN 1; _offered 8 more (its docstring 1; the turn's start read where it comes after the question 5, the
# turn the question was asked in 1, the options kept only for the asking turn or a card's 1); card_codes 2 more (its
# docstring; the turn in its first check and its key, in their lines); grant_from_prompt 1 more (its docstring; the turn
# handed on in its lines); showing's record line names its turn in place of its client, in its lines. synthesis/hook.py
# 1: the note for a code in a card's answer that did not take names the turn rule; the payload's turn read and handed
# on in their lines.
# Then each 32 more, for R5 and R11 (2026-11-25 and 29: a thread a Codex agent spawned claimed its file under its own
# id, CODEX_THREAD_ID, while Codex hands hooks the session's, the id of the thread that began it, so the write check
# and the commit check refused the thread's own claimed paths): a session's seats own their claims as one.
# synthesis/paths.py 22: root_session 20 (its line, docstring 5, its two imports 2, no thread's id 2, the two folders 1,
# each rollout of the thread 1, its first line read in a try 5, the session it names 2, none found 1) with its 2 blank
# lines. synthesis/board.py 8: Session.root 1; mine 5 (its line, docstring 3, the answer 1) with its 2 blank lines;
# holders's and _claim's checks ask it, in their lines. synthesis/cli.py 1: who names a seat's session; the claim
# records it in its lines. synthesis/guards.py 1: check_claimed's docstring. commit_check.claims, worktree's create
# and retire and checkout.index_set read the committing or claiming thread's session in their lines.
# Then the plugin 64 more, in setup.py, so that the full system replaces the plugin directory's starter edition in
# Codex (C11). The starter's name and its list's path take 2 lines. held_skills takes 14, the skills an install from
# this source holds: the whole set's, or the core's and the chosen collections'. starter_replaced takes 38: it asks
# Codex only when its cache holds a copy, reads the whole listing, and removes a copy synthesis covers or keeps one
# with the skills that keep it named. starter_skills takes 8, the source's list for a copy whose folder Codex does not
# show. setup_plugins runs the step after Codex's install and counts its refusal: 3 lines in place of 1. Each count
# includes its function's two blank lines.
# Then the plugin 24 more, all in synthesis-daily-rituals, for a board request of 2026-11-25 (R6): a seat whose workspace
# keeps its plans as ritual-worker artifacts had its day-start recorded with 0 choices while the plan it named put one; the
# core is as it was. decay_sweep.py 16: day_plans 16 with its 2 blank lines (its docstring 3; the cap of each run 1; a
# day's dated plan in each plan folder 3; in each folder of artifacts the runs of that day 3 and the newest up to the run
# named 1; the folder 1, the loop 1, the return 1); the newest day's plans of both kinds read for commitments, in the lines
# the older rule took. ritual_state.py 8: choices' docstring 1 (which plans it reads, and why), the pointer read when its
# name is a dated plan or a run's artifact of that day 3, the plans by where they really lead 2, and a day with no plan
# said rather than read as none 2.
# Then the plugin 46 more, in synthesis-daily-rituals' sync_watermark.py, for a board request of 2026-11-24 (R3): a close
# written the next morning read every target through its logical day, and the gate held each stale against the morning's
# run start; the core is as it was. The module's docstring 4 (the cutoff and why); begin 13 (its signature on two lines
# and its docstring 3; the cutoff read as a day's last second, with that day's own offset on this Mac's clock or in the
# zone of a clock the caller gives, or as a moment, 7 with its comment 2; one that has not come refused 3; the run keeps
# it in the lines it took); window 8 (the run's cutoff and the reading clock 3 in place of 1; what the window says 5, a
# window past the cutoff said with what to record; its cutoff in the answer and its note 1 more); advance 7 (the run's
# cutoff 1; a read through the cutoff behind a store already past it kept as this run's receipt 5; recorded beside moved
# 1); received 5 with its 2 blank lines (a slot's last advance, or a close's read through its cutoff); _judge 2 (covered
# through the cutoff, and read in this run); status 2 (the run's cutoff 1; the surface's row on two lines 1); the command
# line 5 (--cutoff 2; begin's line 1 more; the gate's line 2). mailboxes.py reads each account's receipt in its 2 lines.
# Then the plugin 94 more, for a board request of 2026-12-01 (R14): a dinner and its group ride were both an outside
# organizer's, and a seat's day-start could pass the travel gate only by editing a colleague's events or writing times
# that were not theirs; the core is as it was. synthesis-chief-of-staff's travel_check.py 69: the docstring 8 (`--arranged`
# and why); norm 4 and arranged 27, each with its 2 blank lines (the cross-reference read, each arrangement held to its
# words: its seven fields, a way there or back, a confirmation with its date, an exception only in whole minutes with its
# reason on a way there, its event's and its ride's starts read as times); judge 27 (the cross-reference read 1; the
# host's rides kept apart from the commitments 3; each event's arrangements 1; no line asked of a host's event 2; the
# sides a host's ride stands for, and the ride found or said missing once, 6; a host's ride asked for no fare or ticket,
# and a missing one not said twice, 4; its arrival held to the principal's exception 2; the way back named as the host's
# ride, with the cross-reference's decision, 1; the arranged ways with their real times 6; the arrangements that match
# no event 1); main 3 (--arranged 1; each unmatched one said 2). synthesis-daily-rituals' ritual_state.py 25: CLOCK 1;
# _way 11 with its 2 blank lines; travel 11 (its docstring 2 more; each arranged way held to the check's own shape 1;
# the ways said and the facts kept 8); cmd_record 2 (the deadlines read first, as before, and the travel facts beside
# the line).
# Then the core 249 more and the plugin 252, for the principal's request of 2026-11-20 (BACKLOG A26): quiet hours for
# spoken alerts, heard in the evening and weekend windows only while free/busy shows no meeting under way, quiet when the
# calendar cannot be read, the mute flag kept and a timed override added. synthesis/audio.py 245, new: its docstring 19
# (the rule, the four commands, where the settings live); the imports and the runtime's path 15; DEFAULTS, the clock
# pattern and the unread reason 6; mute_flag, preferences and folder 12, 4 each with their blank lines; settings 27 (the
# preferences read, each setting held to its form, the zone; any that cannot be read refused); _read 8; _moment 14 (a
# time as an aware moment in the principal's zone, in the forms Python 3.9 reads); decide 36 (the mute flag, the
# settings, the timed override, working hours, the evening or weekend window, then the free/busy read: none, a calendar
# not read, stale, not covering now, a meeting under way, each with why); _write 7; turn_on 14 (at most a day ahead, the
# mute flag lifted); keep_busy 33 (Google's free/busy answer or a saved calendar read, cancelled, free and declined
# entries left out, times kept and never a title); _until 12 (HH:MM today, a date and time, or end-of-day); status 8;
# main 32 (the four commands, their exit codes, a refusal in one line); the closing guard 2. cli.py 4: the command in the
# parser 1; its words to its own parser 3, the tuple of such commands in its line. Beyond the core, synthesis-daily-
# rituals' decay_sweep.py 1 (the alert's docstring: its audio keeps the quiet hours) and synthesis-autopilot's
# autopilot_cli.py 2 (the docstring 1; the decision beside the mute flag 1).
# Then the plugin 16 more, for the operations seat's follow-up of 2026-12-01 to R14: the checker refused a host-owned
# dinner while the registrar recorded the morning over it, and overnight travel a host arranges; the core is as it was.
# travel_check.py 9: the docstring 1 (`overnight`); a night said only on a way back, in the cross-reference's check 1;
# the way back's night 7 (why, with its comment 2; the night read 1; a night said for a ride home the same day flagged
# 3; the trip home as the outing the morning follows 1); the late return read against the event's own last day, and
# each way's day and time, in the lines they took. ritual_state.py 7: _way 2 (its docstring 1; a night as words 1; a
# way's day and time, in order, in its line); travel 5 (its docstring 1; a result judged whether or not the workspace
# turns the check on, held to its own days, 1; the day a way back arrives and a night arranged said 2; kept 1).
# Then the plugin 335 more, all in synthesis-daily-rituals, for the principal's request of 2026-11-20 and its addendum
# (R1, the Day Sweep); the core is as it was. day_sweep.py 318, new: the shebang and its docstring 24 (the request, the
# three commands, what each prints and its exit codes); the imports 9, and the bytecode guard with the scripts it builds
# on 8; the declared sources, the answers' words and the recordings' states 9; stop 4 and load 8; plan 53 (the
# workspace's declarations, its ritual settings and the watermark store read; each source from its last verified read,
# held while deferred within the day, never read where declared and unread; a mailbox not due left out; the recordings
# provider held to its form; the repositories counted and left alone; the sweeps of the day); plan_text 25; calendar 53
# (the preferences and the read as meeting_briefs.py reads them; today and tomorrow against each earlier read that
# covers them: new, changed (moved, answered, cancelled), unclear, gone and overlapping meetings, and the briefs to write
# or refresh by the packs meeting_briefs.py assigns); _same 6 and _covers 7; reminders 16 (due by tomorrow and open,
# done since the read before, none in the read said); calendar_text 20; recordings 27 (ready, a running job kept, a
# transcription started only where none is, held, another workspace's, and as a gap a failure after a sweep started it,
# a state it cannot read or a recording pending before and gone from the listing); main 41 (the three commands and their
# exit codes); the closing guard 8 (a refusal is one line and exit 2). meeting_briefs.py 14: judge's first lines become
# principal and checked, which the Day Sweep reads as the day-start does (principal's signature and docstring 2 more;
# its return, 2 blank lines and checked's signature and docstring 4 more; every day a read must cover 1; checked's
# return, 2 blank lines, judge's signature and its first three lines 7). ritual_state.py 3: the day-sweep direction and
# why 1 more; the summary's last Day Sweep 2.
# Then the plugin 10 more, for the rest of R6 (the plate honors a supplied pointer as the record does); the core is as
# it was. decay_sweep.py 6: named_plan with its 2 blank lines (a file named as a plan of that day, a session log not).
# plate.py 6: its docstring 1; build's signature in its line, its docstring 2 more and a pointer that is no plan of the
# day refused 2; its plans read once each by where they lead, the pointer among them, in its line; --pointer 1; the
# call on two lines 1. ritual_state.py 2 fewer: its pointer judged by named_plan.
# Then the core 1 more and the plugin 1, for A26 again: guards.py's SYNTHESIS_WRITES names the audio module's four
# writers (the override, the free/busy read, the command and the file they share), on a line of their own, since a test
# holds that list to every function of synthesis that writes a file.
# Then the core 306 more and the plugin 306, all in synthesis/, for R15 (2026-12-01: sessions with disjoint claims shared
# one checkout whose main and the remote's had both moved on, and one session's tracked and untracked files blocked
# another's merge and push; the principal asked that a session integrate from a clean checkout and land only its own
# claimed work, that completed claimed work be committed at handoff and close, and that another session's work stay
# with its owner, who is told when it waits). synthesis/integrate.py 309, a module of its own: the module docstring 19,
# its imports 11 with their blank lines, the constants 6 (BEGUN over 2, and the blank line before them); then, each with
# its 2 blank lines, _git 3, _out 3, _said 2 and _is_ancestor 2; stopped 8 (the index.lock and the detached HEAD that
# hold a commit, moved from the handoff); checkpoint 22 (exactly the files given, every hook, read back from git, and
# recorded in the board's commits log as the session's); commits 16 (one git log read as each commit's id, merge,
# subject and files); _recorded 3; owner 8 (the live claim over the files, else the claims log); owned 14 (the commits
# log decides, else the claims and the branch alone, one rev-list for the commits no other branch holds); _integrate 34
# (a temporary worktree of the fetched upstream, each change committed there with git commit -C, the push; the worktree
# reset and removed as its own); publish 36 (pushed as it is when the branch holds only this session's commits on the
# upstream, else from the clean checkout; fetched and tried again three times, never forced); _contained 4; _blocking 18
# (modified, staged, untracked and ignored files where the move writes, the folders above and below them included);
# _tell 8 (once an hour); label 4; land 27 (a merge, rebase, cherry-pick or revert someone began left alone; a
# fast-forward or reset --keep; or what waits); _waits 25 (each piece under its owner, a commit already on the upstream
# by content not named, each owner told). synthesis/checkout.py 11: INTEGRATION 1; dirty_by_repo 18 with its 2 blank
# lines, and dirty_under 12 fewer (the full paths of what dirty_by_repo finds); _append 1 (the commits log pruned as the
# journal is); index_set 1 (its commit recorded as the session's); snapshot skips an integration checkout in its line.
# synthesis/cli.py 5: cmd_release 4 (the close's commit in place of the refusal; the hand-over only with --hand-to);
# the parser 1 (release -m). synthesis/project.py 9 fewer: the module docstring 2; record_freshness 1 and _upstream 2
# (read by content, landing named as the step); _handoff_repo 30 fewer (its commit, push and divergence checks are
# integrate.py's); handoff 16 (each repository's changed files, a nested repository's included, and one receipt over them
# all). synthesis/worktree.py 11 fewer: land 11 fewer (integrate.land in place of its own checks). synthesis/guards.py 1:
# SYNTHESIS_WRITES names integrate's six writers in a line of their own, and project._handoff_repo and worktree.land in
# their modules' lines, so a program that calls one waits as one that calls any synthesis writer does.
# Then the core 3 more and the plugin 6, so the commit a shared checkout still holds once a handoff published its copy
# from a clean checkout reads as published, never as a commit no remote holds: synthesis/doctor.py 2 (_unsaved_repo: the
# copies the upstream holds, one rev-list over 2 lines; the log's commit ids and their parse in its lines);
# synthesis/review.py 1 (_repository: a branch whose commits are on its upstream as copies is landed with `synthesis
# worktree land`, its step over 2 lines in place of 1); skills/synthesis-daily-rituals/scripts/repo_state.py 3 (check:
# counted by content in its lines, the copies counted 1; the module docstring's BEHIND 2).
# Then the core 66 more and the plugin 66, for A39 (2026-12-01: in Codex a code typed as a plain approval counted in any
# turn, so a turn that `codex queue` run from a shell, `codex exec`, an automation's heartbeat or an app's tool began
# could carry one): in Codex a typed code counts only in a turn the principal began, judged alike at both hooks.
# synthesis/approvals.py 60: the rule's comment 6; TYPED_TURNS, AGENT, BEGUN_BY over 4 and BEGUN 7; began 26 (its line,
# docstring 3, the record's state read in a try 4, its key 1, the read back to the turn's start 10, a read that fails 2,
# the start kept 3) with its 2 blank lines; begun_by 6 and counted 8, each with its 2 blank lines; showing 5 (its
# docstring 1; a Codex message told 1; each text counted, and what began the turn of a code typed in another turn kept for
# the reason, 3 more); _backing 2 (the reason that names that turn). synthesis/hook.py 6: the harness read once and Codex
# told by it or by a turn its payload names 1; the codes typed in a turn the principal did not begin 1; the note that says
# so 4; grant_from_prompt and the hook's own count ask `counted`, in their lines.
# Then the core 92 more and the plugin 92, for R14's follow-up (2026-12-01: in a Codex session a calendar read through the
# workspace server did not count, so an email stating a time already checked against it drew the code of its own): a
# Codex session's own read counts, and in both harnesses a read holds only the times inside the range it asked for.
# synthesis/guards.py 92: _calendar_reads 16 more than _calendar_read, whose place it takes (its docstring 3 more; the
# rollout's own thread read from its first line 6; a Codex call read from its `item_completed` event 10; each result kept
# with what its call asked for, newest first, 3 fewer); the comment, SPANS over 2, MONTH and NAMED_DAY over 2, 7, and their
# 2 blank lines; _span 16, _minutes 6, _days 17 and _covers 13, each with its 2 blank lines; _time_without_calendar 7 more
# (the words read once for times and days 1; a read that covers each time, and the hold for reads of other days or hours,
# 6). Its datetime import names timedelta in its line.
# Then the plugin 548 more, the core as it was, for R13's requirement 10 (the principal's request of 2026-11-30, relayed by
# the operations seat: protect execution time), through two review rounds. skills/synthesis-chief-of-staff/scripts/
# execution_time.py 543, new: search 99 (up to three trades for each short day after today, best first, each made before
# the next is sought, on the calendar as it stands with the proposed blocks held: a meeting moved beside what is there to
# a time that takes no block and leaves that day's shortfall no larger, the nearest day first and a later one before an
# earlier one as near, never into a week where its meeting meets again, its new time vetted by slot_check.py on the read's
# days, whose day-wide checks a move inside its own day does not answer for; or an optional meeting skipped), judge 91
# (the moment on the minute; the read's window, calendars (none listed is refused) and days checked; each workday
# assessed; the proposed blocks held for the search; the recurring weeks and weekdays; each day's record with its blocks
# placed and to place, its trades and why it has none), records 78 (one record for each event however many calendars
# carry it: copies by id, by title or as busy time on another calendar, only of an entry that takes time or of the
# agent's hold; each entry's kind; the people on it, rooms left out; whose timing binds, by address or by the name the
# calendar shows), report 54 (the plan as text), settings 43 (the preferences checked: target, title, days, markers as slot_check.py holds
# them, the tiers' addresses and names, zone and hours), the docstring 26, assess 23 (a workday's taken time, its blocks,
# the blocks it still needs, the longest free time first, its fragments and shortfall), main 22, causes 17 (a meeting
# with occurrences on two or more of the recurring short days and what a change to it recovers), the imports 12, minus 12,
# union 11, the closing guard 11 (a refusal is exit 2 and one line, never a traceback), movable 7, strings 6, the
# constants 5, kin 5, stop 4, mins 4, total 4, matches 4, the bytecode and path lines 2, the slot_check import 2 and the
# shebang 1, each with the blank lines after it. slot_check.py 5: the deep-work check reads a placed execution block, the
# calendar's own focus time included, and its copy on another calendar, as the day's deep work (the comment 2, the
# block's title and the blocks 2, the focus time gathered as the read is walked 1; the taken time, and the list the walk
# starts, in their lines).
# Then the core 1 more and the plugin 1,751, for the principal's request of 2026-11-30 (R13, requirements 1, 2, 7, 11
# and 12): the forward inventory, each deliverable's records and lead times, the foundation the brief steps build on,
# with the twenty findings of its two reviews mended. synthesis/install.py 1: STABLE_SKILL_SCRIPTS carries
# synthesis-meeting-prep, whose readiness.py every ritual runs from the runtime's copy. synthesis-chief-of-staff's
# occurrences.py 818, new: the shebang and its docstring 26 (the request, the five commands, what they print and their
# exit codes); the imports 13; the bytecode guard, the rituals' scripts and meeting_briefs.py, whose calendar-read
# parser it shares, 4; the refusal's name, the triggers, modes, the runtime's session variables, attendance words,
# changed fields, their ranking, the missing occurrence's words, the epoch and a change request's open states 15; the
# journals 103 (stop 4 and borrowed 10; host 11, a file per machine; seat 5; entries 22, every machine's file read whole
# in time order; held 22, one lock for a read, compare and append; records 19, a record's fields with hand edits kept
# and its claim; holder 10); times and the principal 44 (preferences 17, refused with no timezone; principal 5; when 11,
# a closing Z read as UTC, which Python 3.9 does not read itself; moment 6; shown 5); an entry as an occurrence 87
# (answer 7; is_room 7; snapshot 46, the calendar's words, people apart from rooms, the principal's answer, agenda,
# files and the raw location; load_read 27, each event under its calendar and with its id); the inventory as it stands
# 121 (fold 36, consents merged person by person, a reply's kept against a reconcile that had not seen it; view 67,
# copies by provider id only across calendars, an instance with no original start by its own id, a second live entry on
# one calendar a meeting of its own and a gone copy splitting nothing, the copy first seen keying the work and the copy
# still read, on a calendar whose last read succeeded, standing for it, busy mirrors, look-alikes, conflicts, what was
# said of attendance and how far each calendar's whole reads reached; ordered 4; ends 5; days_of 9); reconcile 99
# (compare 31; reconcile 68, a read older than any the inventory took refused, each read, an invitation's too, and each
# gone recorded once, each change request settled); change requests 168 (domains 7; settle 46, applied, confirmed only
# on an acceptance after the move or a reply and at once when no consent is needed, a reply taken back by a decline the
# calendar shows after it, a person the move added asked, one it removed no longer, back to requested at the old time,
# waiting while missing; request_view 11; change 62, one meeting counted once by title, an all-day one moved by days, a
# new request once one ended; confirm 22, the person's consent alone with the calendar's answer it speaks over, an old
# reply refused over a later decline; attend 20); what is printed 74 (span_text 8, request_text 16, show 15, show_text
# 19, reconcile_text 16); main 51 and the closing guard 13. travel_check.py 42: the docstring 5 (`--inventory` and why);
# absences 28 with its 2 blank lines (the read's own cancellations and declines, the inventory's remote attendance);
# judge 6 (the inventory read 1; an event not attended in person kept apart 5; the remote list and the result's
# `not_in_person` in the lines they took); main 3 (`--inventory` 1; each line not in person 2). synthesis-meeting-prep's
# readiness.py 564, new: the shebang and its docstring 35; the imports 10; the bytecode guard and the inventory's module
# 4; the refusal's name, kinds, statuses, access, editable fields, steps, what a reader checks in the document itself,
# the slug, labels and what ends generated work 14; helpers 97 (context 6; slug 6; occurrence 12, any copy's key to the
# meeting's work key; entry 4; public 7; write 31, one entry when it changes anything, defaults set once, fields
# cleared, a hand edit kept, a claim held; sha 4; text 7; zone_of 10; holidays 10); the writes 184 (discover 40, packs
# for planned meetings, work superseded and restored, promises put as decisions, missing meetings named; decision 5;
# promise 13, an explicit promise lifting a supersession; bound 19 with its 2 blank lines, the version a check is of,
# the one its round started on and 0 before any; require 23, each dependency's fields and its check's version; mark 23,
# a waiver refused there; source 16; version 23, a version only when its bytes change; edit 10; hold 12); status 130
# (assess 90, the six states and what keeps each from ready, a check of no version or of another said, research's
# unreachable sources kept in view, the live copy's time and people, ready only for a meeting the inventory places;
# record 23, ready and reopened kept, a held record's waiting; item_text 17); main 77 and the closing guard 13.
# synthesis-daily-rituals' lead_times.py 326, new: the shebang and its docstring 22; the imports 12; the bytecode guard,
# the runtime's guarded import and the inventory's module 14; the refusal's name, the horizons, settled statuses, the
# principal's own side and the hour's pattern 7; working 4, earlier 8, back 14 (whole working days in the owner's zone,
# each ending by the due time), hours_of 8 and decay_id 4; steps_of 71 (each live deliverable's steps back from its
# decision date through the copy that stands for its meeting, the decisions owed, the steps that cannot be dated or
# whose meeting is missing, the longest chain); plan 67 (the horizon, coverage with each whole read's freshness, late
# and due steps, moved deadlines recorded, nudges grouped by owner and said once); plan_text 34; nudged 19; main 29 and
# the closing guard 13.
# Then the core 514 more and the plugin 700, for backlog C9 (2026-12-01): DeepSeek Harness, steps 1 to 4 of that day's
# research and plan, with the doctor's lines and the live run's checklist; synthesis claimed no protection in dsh until
# that run passed. synthesis/dsh.py 307, new: its docstring 13; its imports 12 with their blank lines; the constants 14
# (PACKAGE, PROFILES, FLOOR and NEXT, ENGINES, FORMATS, FULL, NOT_PROTECTED over 2, the LOG and VERSION patterns, BEGIN
# and END, BLOCK over 3) with the blank line before them; then, each with its 2 blank lines, home 3, installed 5, encode 8
# (a session id escaped by UTF-16 unit, as dsh escapes it), record 21 (the newest generation under the recorded root
# alone; none where two projects hold the id, both encodings are kept, or the file is a link or leads out), owns 4, read
# 17 (the committed lines, each JSON, a session header of a format it reads), _decoded 20 (compression.zstd, else
# Uncounted naming the Python; the complete frames sized, then decoded at once; a frame that does not decode refuses the
# log), typed 6, typed_text 4, _typed 16 (the principal's prompts after a fork's seed marker; a fork's log with none
# refused), prompts 3, _sealed 5, _overlap 8, refusal 24 (the profile; a working or writable folder that holds or lies in a
# sealed one; full access in the log or the call; a sandbox dsh did not report), uncounted 9, showing 11, _key 3, _earlier
# 7, inside 5, version_of 7, package_files 11, digest 6 and setting 18 (a patch's value for one row, read line by line
# for the doctor). synthesis/guards.py 99: the dsh section 82 (its comment 9; DSH_CHANGES 2, DSH_READS, DSH_PACKAGE and
# DSH_ASKS 3, with the 2 blank lines after; _dsh_call 10, check_dsh_change 18, _dsh_args 11 and check_dsh_command 19, each
# with its 2 blank lines); _check 5 (dsh's calls read as Codex's and a shell's, its changes and reads judged, the
# editor's view passed); DSH_FILE_TOOLS 1 and file_tool 5 with its 2 blank lines (dsh's file tools, which no hook
# matcher names; the hook with its config unreadable and the batches ask it in their lines); _env_key DSH_HOME 1,
# PACKAGES dsh's npm name 1, RELEASE_OPTIONS --dsh 1, UNSANDBOXED dsh's two values 1, guarded 1, the shell's
# check_dsh_command 1; HARNESS, the calendar rule and SHELL_TOOLS' note name dsh in their lines. synthesis/doctor.py 79:
# the section's comment 2 and its blank line; dsh_checks 35, _dsh_plugin 20 and _dsh_record 15 (a pinned Python with no
# reader warned of, none pinned unknown), each with its 2 blank lines; CLIENT_ENV and run_checks name dsh in their lines.
# synthesis/approvals.py 16: Uncounted 5 with its blank lines; transcript's dsh branch 3; showing's session 1 and its dsh
# branch 4; _backing's session 1, its call over 2 lines, and its Uncounted 2; typed, answered and ready pass the session
# in their lines. synthesis/paths.py 6: PROGRAM_PLACES the desktop app's CLI 1; transcript_roots dsh's sessions 1;
# harness_settings 2 (dsh's home, its three settings); harness 2 (DSH_SESSION_ID or DSH_SHELL); session_id and INSTALLS
# name dsh in their lines. synthesis/hook.py 4: the prompt hook reads the messages dsh claimed and why none may grant 3,
# `shut` in place of `muse`, with Codex's turn rule on a line of its own, 1; the guard's hook asks file_tool in its line.
# synthesis/sessions.py 2: searches says it cannot tell in dsh; natives passes dsh's logs over in its line.
# synthesis/install.py 1: KEPT dsh's four and SYNTHESIS_DSH_BIN. Beyond the core: skills/synthesis-onboarding/scripts/
# setup.py 168: the usage line 1; the dsh section 160 (its comment 6 and blank line, dsh_version and DSH_SKIPPED 2, then,
# each with its 2 blank lines, dsh_files 12, dsh_tarball 18, dsh_differences 5, _dsh_approve 14, _with_block 10,
# install_dsh 46 and remove_dsh 30); main 3 (--remove 1, the dsh step 2; the command and no restart line in theirs);
# _uninstall 4 (it stops while the adapter is installed); the import of dsh in its line.
# skills/synthesis-skills-manager/scripts/release.py 8: the docstring's line 1, --dsh 2, the dsh step 5; MANIFESTS, the
# manifests' line, `unset` and complete in theirs. The root conftest.py 10: no test runs this Mac's dsh or reads its home.
# BACKLOG A40 (a Codex session's report of 2026-12-01: the context doctor run from a plugin cache by plain python3 waited
# as a possible change of the guard's settings, its hold naming no cause and no line to run instead), each 11 more, all in
# guards.py, no decision changed. _self_grant 9: twin 2 (the runtime's own copy of a script it carries, no kit script),
# quiet 1 (a line that writes no file but /dev/null), unsited 1 (plain but for -s); copy 1 more (the config the runtime's
# copy follows, read as for its own run); the note 4 more (the command with -s, the clause for a script that runs git
# itself, the cause for a copy or a run without -s, then); heard reaches a line plain but for -s in its line.
# check_git_programs 2: its docstring 1, its hold 1 (whichever copy runs git there; cat, head or grep read it).
# BACKLOG A41 (2026-12-01: setup's --codex-user-hooks switches the plugin's copies off, Codex's Hooks panel shows them as
# something to turn on, and turned on there every hook ran twice), each 96 more. synthesis/codex.py 348, new: 296 moved
# word for word from doctor.py with their spacing (STABLE_HOOK and EVENTS 3; STABLE_SPELLINGS, stable_rest and
# calls_stable_hook 25; codex_hook_hash 21; CODEX_HANDLERS, codex_hooks_problem, codex_user_declaration, _declared and
# _runs_as 49; codex_covers and codex_hooks_key 11; _snake 2; the strict TOML reader 173; the 12 blank lines between
# them), its docstring 4, its imports 5 and the blank line after each 2; PLUGIN_FOLDER 1; codex_user_declaration 2 more
# (the folder only the plugin's own copy names, left out, and its docstring); stands_down 38 with its 2 blank lines (the
# proof the hook decides by and the doctor proves the stand-down with, config.toml read only once a group there runs as
# the plugin's). synthesis/doctor.py 284 fewer: the 296 moved and
# its shlex import 1, which only they used, the import of the moved names 3, stands_down in its line; check_codex_trust 9
# more (its docstring 3, a copy switched on that stands down 2, the warning 4); _note_waits' docstring 1 (a warning waits
# on no hook), its test in its line. synthesis/hook.py 32: _stands_down 30 with its 2 blank lines (Codex's hooks.json
# read for the stable hook before the proof is asked), and its call in main 2; the docstring names the folder in its line.
# Then the plugin 1,546 more, for the principal's request of 2026-11-30 (R13, requirements 3 to 9): the brief pipeline,
# built on the readiness records, with the fixes of its two reviews; the core is as it was. synthesis-meeting-prep's
# brief.py 1,428, new: the shebang and its docstring 38 (the request, the ten commands, what they print and their exit
# codes); the imports 12; the bytecode guard, the scripts' folders and the inventory's and the linter's modules 6; the
# refusal's name, the journal, the kinds of source and of fact, the scopes, an action's states and endings, the records
# a loop rests on, the settled statuses, what is checked of one version, the principal's own side, the slug, the block
# and header patterns, a guest with no address, the last look, the entries a line shows, the rows built from other
# records and the labels 27; helpers 219 (context 9; slug 6; words 6; listed 5; at 4; moment 4; shown 4; opt 4; and_list
# 5; digest 4; scope 6; meeting 13, any copy's key to the meeting's work key; records 4; part 4; of 5; clean 4;
# versions_of 4; written 10 and stale 7, an approval of the version the principal read; latest 6; put 16, one entry when
# it changes a record, a deliverable another seat claims left as it is; claimed 6; readiness 11, its commands run
# through its interface, never around it; waits 4; taken 16, another session's board claim on a file this writes; inside
# 6; write_file 7; subjects 5; known 6; carries 4; plain 7, no restricted word in what the script writes; outside 9, no
# restricted word in a search outside the workspace; shareable 8); the records 230 (restrict 10; source 52, its kind,
# read time or version, the workspace's own account and the fact it supports, a read an early brief waits for kept as a
# readiness prerequisite; needed 10; item 20, a request apart from an inferred contribution; fact 16; search 24, a
# bounded read or a named gap; reach 24, a send or share only to the pack's readers and only while it is current; action
# 74, draft, staged, approved, sent or done and acknowledged, sent only on a source read after it, a principal-only
# action approved by no one, an approved one unchanged and approved again for a new version, its delivery marked); what
# a brief holds 285 (admits 13, the readers each record's scope and subject admit; effective 7; room_of 5, a guest with
# no address a reader nothing admits; refresh 18, the latest sweep and the occurrence, thread and messages read after it
# and after the meeting changed; usable 18; deadlines 5; judged 31, an item answered only by a fact of the kind it
# needs; pending 20; prep 32, a check of the brief named without its state; own_open 8; next_check 28, the brief's own
# checks in the status's; bearing 4; carried 14; diff 4; changes_since 43, every field of each record its readers see
# and each row built from other records; assemble 35); the text 195 (names 8; change_text 26; capped 5; header 10;
# status_block 10; lines_of 41, the rows held for the principal, waiting on others, open, restricted and carried in;
# room_block 10; evidence_block 26; wrap 4; blocks_of 4; compose 51, its blocks written again and every other line kept,
# a hand edit never written over); writing and status 180 (audience 10; filename 7; write 81, one file updated in place
# for the readers it was first written for, its version and each source's own read recorded through readiness.py, a
# write cut off finished by the next; standing 18; status 41, a met meeting's waiting actions kept; status_text 23);
# closing the loop 149 (end_of 8; capture 26, the words said from a transcript alone; following 9; loop_text 36; close
# 70, written once to the owning project, each commitment carried into the next meeting); main 74 and the closing guard
# 13. prep_lint.py 79: the docstring 6 (--brief and --share); math 1; the screen, its width, a pasted run, the status
# lines and the patterns of an evidence heading, a comment, a marked line and a link 11; check_brief 33 (R14 and R15)
# and check_share 21 (R16), each with its 2 blank lines; lint 3 (its signature on two lines, and its two checks); main 4
# (three options, and the call on two lines). synthesis-daily-rituals' meeting_briefs.py 39: the docstring 5 (--store);
# subprocess 1; packs_of 2 (a room's pack passed over); evidence 25 with its 2 blank lines (brief.py status: a changed
# brief refreshed, an early one named, a meeting moved to another day matched by its id); judge 2; report 3; main 1.
# BACKLOG A42 (2026-11-19: a sub-agent's select_browser succeeded and the guard refused its next browser call three
# times, reading its session's transcript), each 32 more, all in guards.py. _own_record 24 with its 2 blank lines: its
# docstring 7; the session's main thread as before 3; the session's transcript past links 1; Claude Code's folder of
# records, the Claude home `_seat` found or the environment's, 1; the sub-agent's record by `_record`, past links, for an
# id that names one file 1; its folder and whether the transcript lies in Claude Code's 1; the record kept 2; the hold
# 5. check_browser 7: its docstring 1; the record of the agent making the call and its hold 3; the selection's record
# names the sub-agent, over 2 lines 1; the record is the calling agent's, and whose it names in the refusal 2; the
# confirmation reads that record in its line. The section's comment 1 (the agent making the call, the incident).
# A42's review round 1, each 19 more, all in guards.py. _agent_file 15, new, with its 2 blank lines (its line and
# docstring 5; the record in one folder, past links, 3; the direct record, then each run folder of workflows/ by one
# listing, 3; a folder that cannot be listed 2), which _own_record asks in place of `_record`, in as many lines.
# _last_selection 4: its docstring 4 more (that call's own result alone; only lines that name select_browser searched
# for its id, so a record without the call costs what the newest-call read did); its body 14 as before, the call matched
# by the id the selection kept. check_browser keeps the payload's tool_use_id with the selection and asks for that call,
# each in its line.
# Guard hardening H6 (P1 of C2's second review, 2026-11-20, and F1 and F2 of H6's own first review: a file tool's write or
# a shell redirect to /System/Volumes/Data, /.nofollow or /.resolve/<flags> followed by a protected path, or through
# /.vol by inode, passed every protection, and a link made on the line to / let a redirect through), each 37 more.
# synthesis/paths.py 30: spelled 1 (its docstring; it compares what firmlinked names, in its line); firmlinked 23 with its
# 2 blank lines (its docstring 7, its body 13: every second spelling the kernel resolves taken off the front, as many as
# lead); real 5 with its 2 blank lines; _named_homes' docstring 1 (each value as its firmlink names it, in its line).
# synthesis/guards.py 7: BY_INODE 3 with its 2 blank lines; _cli_owned 3 (its docstring 1, the refusal of a path by inode
# 2); _real's docstring 1; _protected_roots names BY_INODE in its lines; _real, _checkout, check_deploy, check_pr_gate,
# _unread, _spells, _osa_source, _acts_outside, _http_body, _mcp_calls, _posted_bodies, check_outgoing and _hook_folder
# take paths.real, _real or firmlinked for os.path.realpath in their lines, and _spells and _self_grant join a link's
# target to the rest with one slash in theirs. synthesis/board.py, sends.py and commit_check.py: normalize, message_text
# and identity take paths.real, in their lines.
# Guard-hardening H1-F1 with its review's round 1 (2026-12-01: `synthesis doctor --seal`, read outside a sandbox on the
# principal's Mac, named a launch agent's program under Application Support as `~/Library/Application`, having joined
# its argv with spaces and split it again, and never named the Python program the catch-all purge's agent script ran
# from the write area; round 1 found a comment read as a file run, and the read's misses in its own class), each 134
# more, all in synthesis/sandbox.py. _commands 13 more (its docstring 4: the argv kept a list, each command's start
# folder, an unreadable plist; the MCP tables 3, each project's own start folder and the argv a list; the plist 6, one
# this user cannot read unread, one that does not parse passed over, ProgramArguments as text, launchd's Program and
# WorkingDirectory); _expand 6, new, its name and base lines moved word for word from _paths_in; _paths_in 22 more (its
# docstring 4; the argv's flag 1; read 11 with its blank line, each path with how it is used, run, handed or named, and
# a relative one read where its command starts; the loop 6, an element whole, a -c string after a shell or Python as
# text wherever that stands, a relative program or handed file, a flag's value); _script 20, new (a script's text, a #!
# file or one handed to an interpreter, read whole up to SCRIPT_LIMIT with its full-line comments left blank; a folder,
# a device or a pipe never opened, nor a pipe swapped in since left to hold the read; one that cannot be read named with
# why); _forms 5 and writable 12, new (the file, and the entry at each depth of the path, so a link anywhere along it in
# the write area is writable, a folder link among them; nothing in the sealed set, nor a folder that holds part of it;
# the connector's installer and doctor ask it of a copy); loose_commands 33 more (its docstring 6; each path judged
# once a read, the verb runs or reads or writes, each script read one level deep for the distinct paths it names, each
# in the write area named with its chain, each unread file named with why; 2 blank lines); config_read 6 more (every
# file named, no longer the first six; the chain and its verb; the unread, a plist among them; unknown, never ok, when
# nothing else is found). The constants WHOLE, HANDED over 2 lines, COMMANDED, RELATIVE, SHELLS, RUNS and SCRIPT_LIMIT
# 8, and PATHLIKE in its line (a path after #! or a backtick, and a colon ends one, so PATH's entries come apart); the
# import of expat's error 1; 8 blank lines. H1-F3 adds none: the connector's installer and doctor are shell.
# BACKLOG A45 (the principal's ruling of 2026-12-01 20:15: in Muse every message naming a time waited for the code of its
# own, since the calendar rule read no Muse record), each 70 more, all in guards.py. _muse_record 15, new: its signature 1,
# its docstring 6, the glob import 1, the sessions folder (the hook's environment's, or from a shell the account's own
# home's) 5, the search by the session's id 1 and the answer (the one such file whose path is its real one) 1.
# _muse_reads 42, new: its signature, its start, its loop and its return 4; its docstring 8; mine 8 (a line read only where
# it names the session) and the blank line before it 1; the calls to a tool that reads a calendar 11; the tool's ends that
# name one of them 10. MUSE_SESSION and MUSE_CALL 2, and 6 blank lines, 2 before each new function and the comment after
# them. _calendar_reads 3 more (its docstring 1, a Muse record handed to _muse_reads 2; its signature in its line);
# _time_without_calendar 2 more (its docstring 1, the Muse session's id 1; the harness read once in the line with the
# release, and the hold that says no read is seen kept for DeepSeek Harness and a sub-agent in its line).
# A45's first review round (2026-12-01: Muse's hook names no agent_id, so a sub-agent was not told apart; a reused call
# id brought a failed or stale read back; a time too large to read raised), each 26 more, all in guards.py. _muse_reads 10
# more: its docstring 5 (a read bound to the call the guard judges; an id spent at its first end and taken over when a
# later call reuses it); mine 1 (a time too large to read is a malformed line); the committed calls read for the call
# judged and for any id still asked 1, the call judged found by either of its ids 1, and an id a later call reuses
# dropped 2; an end spends its id 1, and the test of how it ended in one line, 1 fewer; None for a record that holds no
# such call in its return line. _muse_record 6 more: its docstring 2 (a sub-agent's record under its parent's folder),
# the id's shape checked first 2, the date folders both searches share 1, and the answer, the record and whether the id
# is found only as a sub-agent's, 1. _calendar_reads 2 more (a Muse record that holds no call judged answers None; its
# signature and docstring in their lines). _time_without_calendar 8 more: its docstring 3 (a read bound to the session's
# own call; a sub-agent's call and a shell's held) and the Muse branch 5 (the session's id, its record and whether it is
# a sub-agent's, its reads for the call the payload names, and the hold for a call the record does not hold, all before
# the holds return; the other harnesses' record in a branch of its own).
# BACKLOG H7 (guard hardening; review round 2 of the C2 seat change, P2: an MCP server's file tools rewrote the guard's
# settings with no code, and while the config could not be read reached the sealed approvals and a transcript unjudged;
# then H7's reviews: round 1, a path written as a URL, a server's own folder, the desktop app's views; round 2, an address
# with no climb in a protected folder, change_directory, the views by whole name), each 144 more. synthesis/guards.py 143:
# the MCP section's comment 6 more; MCP_WRITES 1 more (the words that make a name a writer beside a verb that reads);
# MCP_PATH_ENDS 1 (a key ending in file, dir, folder or uri names a path, its whole keys beside it in MCP_PATH_KEYS's two
# lines); MCP_URL 1; DESKTOP_VIEWS 3 (the desktop app's and Codex's own views, by whole name) and DESKTOP_ACCESS 1 (its
# change_directory and request_directory); ROOT_VERBS and ROOT_NOUNS 1 and ROOT_KEYS 2 (a call that sets its server's
# folder, and a folder a call names); mcp_reads 12 with its 2 blank lines (a name that only reads: a verb of sends.READS or
# a screenshot, and no word that writes, says or uploads; the views); _sets_root 8 with its 2 blank lines; _mcp_spellings
# 12 with its 2 blank lines (a path string as written, joined to its folder, unless an address whose path never climbs, and
# a file URI as its decoded path); _mcp_targets 37 with its 2 blank lines (the path arguments at any depth and in lists, a
# copy's source only read, a relative path also from CLAUDE_PROJECT_DIR and from each folder the call names, an address
# that never climbs as written where that folder lies in a protected place, a folder judged with each protected place
# inside it); check_mcp_root 36 with its 2 blank lines (the session's folder passes, one that holds or lies in a protected
# place is refused, any other waits for the principal's code); check_mcp_access 17 with its 2 blank lines (a folder the
# session would write in, refused for one that holds or lies in a protected place, saying so); _file_checks 8 with its 2
# blank lines (the file tools' four checks, which an MCP tool's write meets too); check_mcp_write 5 fewer (it routes
# through them, check_mcp_root or check_mcp_access); guarded 2 more (its docstring, and every MCP tool but one whose name
# says it only reads); _file_targets 2 (an MCP tool's paths, read in the session's folder); _check 2 fewer (the file
# tools' branch through _file_checks); check_file_write, check_settings_write and check_hook_writes pass the folder in
# their lines, and _check's MCP line the session. synthesis/hook.py 1: the unreadable-config branch's comment.
# Guard hardening H1-F6 (a finding of synthesis-ecosystem-engineering's A54 work: from Codex 0.173.0-alpha.3 a hook
# that times out lets its call through unless it says onFailure block), each 2 more: synthesis/sandbox.py's
# managed_hooks docstring 2 (the guard's onFailure block, which Codex 0.171 ignores, and why); the key itself in its line.
# H1-F6's review round 1 (F5, 2026-12-02: an older release's requirements, installed until the principal installs this
# release's, read as no managed hooks, so the doctor's Codex trust line judged hooks Codex does not run), each 23 more:
# synthesis/sandbox.py 22: GUARD_HANDLER 3 with its 2 blank lines (the guard's command in a PreToolUse handler's table);
# managed_hooks_hold 7 (its docstring 2; the installed file read, an administrator's, outranked by none and holding the
# keys, 6 lines for 1); _runs_guard_only 12, new with its 2 blank lines (its line and docstring 3; the file read whole,
# as Codex refuses one it cannot, and each command a PreToolUse handler gives 5; hooks on, managed hooks only and the
# guard among them 2). synthesis/doctor.py 1: check_codex_managed_hooks names an older release's copy.
# BACKLOG A48 and A49 (2026-12-01, setting up a second Claude Code folder for the principal's work account: setup's
# runtime step asked a code to install the runtime over itself, and the release left each folder in claude_homes a
# release behind), the core 41 more and the plugin 127, no guard decision changed. synthesis/install.py 41: _would_change
# 31, new, and its 2 blank lines (its signature and docstring 8; current and the release folder its name gives, and that
# folder's HASH, 6 with the try; the staged copy's listing against the folder's files 1; the day-end copies 2; every
# launcher and copy install writes, and those that differ, 4; their record 2; a record waiting to move 2; the config 1;
# git's hooks path 2; what cannot be read, and the answer, 3); install 4 (its docstring 2, an install that would change
# nothing; the answer that says so 2; the lock's call and the compile's comment in their lines); _install_locked 3 (its
# docstring 1, the check before the code 2; whether anything was to change returned in its lines); the module's
# docstring 1. Beyond the core: skills/synthesis-skills-manager/scripts/release.py 85: the docstring 2 (stage 5 names the
# other Claude folders); contextlib 1; install_and_verify 14 fewer (one harness's install and verification moved out; the
# other Claude folders' step 3 and its docstring 1 more); then, each with its 2 blank lines, install_harness 25 (moved
# from install_and_verify, with a label naming the folder), claude_seats 7 (the folders the doctor checks, less this
# process's own), _config_dir 5 and seat 10 (CLAUDE_CONFIG_DIR as a folder's own sessions have it, put back after),
# signed_in 6 (`claude auth status --json`) and install_seats 31 (each folder under the doctor's label: one not there,
# Claude Code missing, not signed in or not saying, each named; else installed and verified; a config that cannot be read
# named). skills/synthesis-onboarding/scripts/setup.py 1: install_runtime's docstring (the code only where it changes).
# A48 and A49's review round 1 (2026-12-02: a code that bought nothing, a launcher read as written that could not run, a
# folder not signed in held behind), the core 50 more and the plugin 54, no guard decision changed. synthesis/install.py
# 54: _written 9, new, and its 2 blank lines (a regular file of its own, 0755, holding the text); _unlike 8 and _leads 6,
# new, each with its 2 blank lines (what makes a folder of the release's name other than the staged copy; `current` the
# link an install makes); _install_locked 22 more (its docstring 2; the listing read once 1; the old switch's 8 lines, a
# folder of the name reused as it was and the release's refusal of one that differed, gone; in their place HASH and
# SOURCE written first 2, the folder judged, unreadable a difference, 4, a differing folder's bridge, checked, `current`
# led to it, 9, the folder to the archive 3, the copy into its name 2, the switch wherever `current` is not that link 1,
# the bridge removed once `current` leads to the release 2, a failure keeping the bridge `current` leads to 4);
# _differences 3 more (its docstring 2; a link, or anything that is no folder, counted, and only a regular file read, 1);
# _write_exec 2 more (a leftover temporary file removed, never written through); _would_change 2 fewer (`_leads` and
# `_unlike` asked); refresh_launchers asks `_written` in its line. synthesis/doctor.py 4 fewer: check_hook_script asks
# install._written in place of reading the text under a try. Beyond the core: skills/synthesis-skills-manager/scripts/
# release.py 4: install_harness 2 (`then` on a line of its own, its docstring 1; the step on the NOT verified line in its
# line) and install_seats 2 (its docstring 2, `then` over 2 lines 1, the missing folder's line 1 more, the refusal of a
# folder not signed in, 6, gone, and the note after its install 4).
# BACKLOG A55 (2026-12-02: a release runs the installed runtime's tool, the release before the one it installs, which
# wrote the launchers with its own older text and judged the new install with its own older doctor), the core 8 more and
# the plugin 50, no guard decision changed. synthesis/install.py 7: REFRESH 2, new (the package's own refresh_launchers,
# for a home its arguments name, its imports writing no compiled code); _install_locked 6 (its docstring 4; the release's own run
# after this module's launchers, and this module's again where that run fails, 2); _pinned_run's arguments after the
# package in its lines; the unused json import 1 fewer. synthesis/doctor.py 1: main's --json gives each check
# waits_on_person, its line wrapped. Beyond the core: skills/synthesis-skills-manager/scripts/release.py 42: the
# docstring 2 (stage 6 and the exit name the installed doctor); DOCTOR_SECONDS and STATUSES 2, new, and their 2 blank
# lines; doctor_checks 16, new, and its 2 blank lines (signature and docstring 5; the report read, and no report or no
# checks refused, 4; each check read, one it cannot read refused, 4; whether it waits, and the answer, 3);
# installed_doctor 21, new, and its 2 blank lines (signature and docstring 7; the command, the clock and the run 3; no
# end or no start on one line 3; the report read, one it cannot read on one line, 5; the report's lines, what waits and
# the verdict 3); main 5 fewer (the closing check's 8 lines, the doctor run in its own process, become 3).
# A55's review round 1 (2026-12-02: launchers that fell back to the installer's own said nothing of it, no test held the
# call the installer before makes, and the closing check took a report whatever exit came with it), the core 17 more and
# the plugin 22, no guard decision changed. synthesis/install.py 17: _pinned_run 6 (its docstring 1; an interpreter not
# pinned, said, 2; the run on one line, 1 fewer; its limit reached, said, 2; its last line on stderr, or its exit, 2);
# install 6 (its line built, and on a fallback the launchers named as this installer's, why, and the session start
# that writes the release's own with no code, with why the release launcher's --install-only is no such step, from
# review round 2); refresh_launchers 3 (its docstring: the installer before's call, under its lock, and
# the contract a frozen copy holds); _install_locked 2 (its docstring 1; the release's run's reason kept and returned 1);
# _compiled reads the reason in its line. Beyond the core: skills/synthesis-skills-manager/scripts/release.py 5:
# installed_doctor 5 (its docstring 1; a report whose exit disagrees with it, no verdict on one line, 4).
# BACKLOG A54 and A47 (2026-12-02: Codex 0.173.0 hashes a hook's onFailure, so the doctor called the guard trusted while
# Codex skipped it; and Codex's Hooks panel listed the plugin's copies of the hooks, whose approval every release broke),
# the core 59 fewer and the plugin 5 fewer, no guard decision changed. synthesis/hook.py 32 fewer: _stands_down 28 and
# its 2 blank lines gone; main 2 fewer (its call and comment). synthesis/doctor.py 25 fewer: _version_probe 25 in place of
# _version_ok 21 (what the command prints kept, in a file); installs 12 in place of claude_installs 11 (the harness named);
# codex_version 15, codex_versions 11 and codex_trust_version 17, new (each Codex on the Mac asked its version, by what it
# prints or its package; one version all share, a fault where two straddle 0.173.0-alpha.3, unknown where one names
# none); _trust_problem 15, new (disabled, untrusted, modified, or approved before the upgrade); PLUGIN_IDS and
# PLUGIN_COPIES 2; check_codex_trust 39 fewer (58: the manifest's empty hooks, the four declared once, enabled and
# trusted, the old copies' state named on the ok line; the plugin's copies, switches, fingerprint and baseline gone);
# harness_checks 4 more (the versions and the manifest); _note_waits' docstring 1 fewer; gone: codex_plugin_hash 23,
# codex_trust_baseline 6 (to codex.py), codex_switch_lines 16, check_codex_hooks_file 7, SETUP_MARK 1 and the struct
# import 1; the spacing the same. synthesis/codex.py 2 fewer: version_key 8, hashes_on_failure 5 and VERSION,
# ON_FAILURE_FROM and BEFORE_ON_FAILURE 3, new; codex_hook_hash 4 more (the version, onFailure in its hash);
# codex_hooks_problem 4 more (an onFailure Codex refuses); codex_trust_baseline 7, moved from the doctor; the re and
# struct imports 2; spacing 4 more; codex_user_declaration 2 fewer (no folder to strip); PLUGIN_FOLDER 1 and stands_down
# 36 gone. synthesis/paths.py and review.py: docstrings and a check's call in their lines. Beyond the core:
# skills/synthesis-onboarding/scripts/setup.py 45: codex_hooks 88 and remove_codex_hooks 34 in place of codex_user_hooks
# 96 and codex_user_hooks_on 6 (20 more); _without_plugin_state 44, _plugin_state_out 16, _pruned 5 and _text_of 6, new
# (synthesis's state for the plugin's copies taken out of config.toml however spelled, the edit read back, the
# fingerprint Codex pinned moved aside); _hashes 4 more (by the Codex's version, or both sides of 0.173.0-alpha.3);
# guard_folder 5 in place of guard_plugin 7; _switches 34, _state_tables 10, SWITCH and USER_HOOKS 2 gone; setup_plugins
# 4 fewer and main 3 fewer (no option); spacing 5 more. skills/synthesis-skills-manager/scripts/build_collections.py 3:
# manifests 1 (the core's Codex manifest declares no hooks) and verify 2 (a core's that does not is refused).
# skills/synthesis-skills-manager/scripts/release.py 6: main 6 more (the declaration after the runtime's install, a
# refusal leaving the release not complete), install_harness 2 fewer (the step moved out), the docstring 2 more.
# A47 and A54's review round 1 (2026-12-02: a Codex whose only guard was the plugin's copies runs none once Codex
# reinstalls the plugin, and the doctor named no exact step; a Codex that named no version hid every other fault; setup
# declared from a plugin a pinned marketplace still held, and a config.toml it could not edit left Codex with no guard),
# the core 21 more and the plugin 52, no guard decision changed. synthesis/doctor.py 21: check_codex_trust 25 more (its
# signature 1 and docstring 4; hooks.json not there naming the step 1; the events declared nowhere in one line naming
# the plugin step exactly, 2 more; each approval judged by the hash of each Codex here, or by both where one names no
# version, with the fault of Codexes on both sides, from codex_trust_version, 12 more; unknown only where the two hashes
# disagree 5); codex_trust_version 17 gone (its work in check_codex_trust); codex_step 6, STEP 2 and VERSION_TIMEOUT 1,
# new (codex_trust_version's 2 blank lines are codex_step's); codex_version 2 more (its docstring 1; a build from source,
# 0.0.0, names none 1); codex_versions 1 more (its docstring; each Codex asked at once in the lines it had);
# harness_checks 1 more (the plugins the whole listing holds, for the step). Beyond the core:
# skills/synthesis-onboarding/scripts/setup.py 31: _copies_out 30, new, and its 2 blank lines (config.toml's reading and
# edit, the fingerprint and their notes, moved from codex_hooks, 12; each failure a note that the declaration stands, a
# file it cannot read as text among them, 12; its def and docstring 6); codex_hooks 1 fewer (the plugin's Codex manifest checked, a refusal naming the pinned
# ref, 10; its docstring 1; 12 fewer for what moved out, the default note in its return and its writes in one line less).
# A47 and A54's review round 2 (2026-12-02: three open items fixed before the release: the upgrade step stopped before
# the Codex declaration wherever the runtime's move waited for the principal's code; the refusal of an older plugin
# told a person on stable to pass --ref stable; the ok line named the next run as what clears entries setup's cleanup
# keeps refusing), the core 3 more and the plugin 41, no guard decision changed. synthesis/doctor.py 3: check_codex_trust
# 3 more (its docstring 1; setup's record read once for its groups and its cleanup 1; what clears the entries, the next
# run or the reason setup kept with the hand that takes them out, 2, the ok line a line shorter). Beyond the core:
# skills/synthesis-onboarding/scripts/setup.py 38: runtime_runs 4, new, and its 2 blank lines (the stable hook in place
# and runnable, which codex_hooks and main ask); declare_meanwhile 12, new, and its 2 blank lines (as ruled, Codex's
# guard alone declared from the plugin Codex holds while the runtime's move waits, no plugin installed and no other
# setting, a refusal said before the wait); main 5 more (that wait kept over a runtime that runs, the declaration said,
# then the wait raised as before); _copies_out 8 more (its docstring 1; the reason kept and the note composed once in the
# lines it had; setup's record given the reason, or rid of it, 7, with a record that cannot be written changing
# nothing); codex_hooks 5 more (the plugin's name and marketplace 1; the refusal on stable, main or no ref naming the
# plugin as older than this release and the two Codex commands that bring it current 3; its docstring 1, the cleanup
# left to a later run in its return's line).
# 5.41.0 joins A55 and A47/A54 on 5.40.0 (core 28,802, plugin 61,399): the core 28,792 (A55 25 more, A47/A54 35 fewer),
# the plugin 61,560 (A55 72 more, A47/A54 88 more, and 1 more where the merge joined the two rewrites of release.py's
# docstring: stage 6 names both the declaration in Codex's hooks.json and the installed runtime's doctor).
# Review round 1 of H1-F6, F6 (a dry run of Codex's config said "would enabled"), the plugin 10 more:
# skills/synthesis-onboarding/scripts/setup.py: DONE 1 and _tense 5, new, with their 4 blank lines (each note in the
# run's tense, the first verb's base form for a dry run); configure_codex's return the same line.
# Guard hardening H13 (A43, from the parked-list packet's research of 2026-12-01: `git commit --no-verify` ran with no
# code on real checkouts on 2026-10-06 and 2026-10-21, and no other way to skip the commit check for one command was held
# either), each 192 more, all in guards.py. The section's comment 12 (the rule, the incidents, what waits and what does
# not) and its tables 16 with their 2 blank lines: COMMIT_HOOKS 2; GIT_TAKES 6, the options of commit, merge and pull
# whose value git's parser takes; SKIPS 2, commit's as git abbreviates them; MERGES and NO_COMMIT 4, merge's pairs
# named once (its --abort and --quit among what makes no commit) and pull's with its rebase; CONFIG_VARS 2. _git_options 22, new with its 2 blank lines (its line and docstring 5; the
# words read up to `--` 4; a long option and the word it takes 4; a short one alone or in a bundle, and the rest of the
# bundle or the next word its value takes 6; its return 1). _skip_flag 18 (its line and docstring 4; each option read as
# git reads it, the last of a pair winning, and whether the options make no commit 6; the words as they are when none
# turns the hooks off 2; the words without those that do 3, and how they are written 1). _applied 22 (its line and
# docstring 5; every assignment the line holds, where it cannot be read so far, 2; the line's bare assignments and
# exports, then the command's own words in front of its program, env's -i and -u among them, 13). _hook_skips 63 (its
# line and docstring 3; the line read, and each git command that may make a commit 5; the line's bare assignments and
# exports, read once 6; each git command's variables, configuration and repository 4; an alias as git expands it, a shell
# alias and one the guard cannot read 16; the subcommand 1; a shell alias's commands judged where git runs them 2; the
# options that turn the hooks off 3; the hooks folder the line gives git against the one git would use without it, an
# include not there yet among what it cannot read, 7; what the hold says of it and the command without it 12; the entry
# and the return 2). check_hook_skip 19 (its line and docstring 3; nothing found 3; the code of exactly that command 4;
# the hold, naming the rule and the command without what turned the hooks off, 7). _check's dispatch 1. _git_line 36,
# new with its 2 blank lines (its line and docstring 5; _git_programs' reading of the line's own configuration, moved,
# 27, with `look` reading NO_FILE and a variable the line unsets read as unset, in their lines; the -c and --config-env
# entries read after GIT_CONFIG_COUNT's and GIT_CONFIG_PARAMETERS', as git reads them, 1; its return 1), and NO_FILE 4
# with its 2: HOME, GIT_CONFIG_GLOBAL and GIT_CONFIG_SYSTEM set empty or unset, read as git reads them. _git_programs 23
# fewer (the 27 lines moved), then 4 more: its docstring 1 (an alias
# counts only under a name git runs no command of its own under), its own `env` 1, its call of _git_line 1 and the alias
# test on two lines 1; its subcommand and whether git runs a command of its own under it share a line. GIT_VALUE_OPTIONS
# takes --attr-source in its line.
# H13's review round 1 (2026-12-02: a GIT_CONFIG_COUNT git reads as `+1` or ` 1` that the guard read as none, in both
# checks; the flag, the subcommand or a -c key through a variable the line sets, a substitution or words xargs hands; an
# alias named lfs where git-lfs is not installed, which 5.38.0's program check had judged; git's dashed git-commit and
# zsh's noglob, nocorrect and builtin before git; an include past the guard's read; and a hold that named a command
# other than the same line without its skip), each 84 more, all in guards.py. WRAPPERS 1 (noglob, nocorrect and builtin,
# for every check). _git_config 1 (its docstring; a file longer than its read ends in an include of no value, in its
# return's line). _git_line 2: GIT_CONFIG_COUNT read as git's strtoul reads it, and only as far as the first key the
# line does not give, 3 lines for its 2, and a count it cannot read 1; the includes it cannot read counted once they are
# followed, moved. _git_programs the same 53 (whether git runs a command of its own asks _own_command with the line's
# variables, and an include it cannot read is named so, in their lines). The section's comment 4 (git's dashed command,
# each reading of the line's variables, a word it cannot read, a command the line builds and the line the hold names: 7
# lines for 3). SPELLED 2, new (what spells a skip in the text that feeds a word the guard cannot read). _own_command 9,
# new with its 2 blank lines (its line and docstring 4; the PATH git gets, the line's if it gives one, 1; a command of
# git's own, git-lfs only where it is on that PATH, 2). _git_options 3 (its docstring 1; a word, a long option's name or
# a bundle's letter it cannot read 2, the letter in its lines). _skip_flag the same 18 (its docstring 4 for 3; the words
# it cannot read 1, and in its first line; the cuts that take the options out of the line 4 in place of the 6 that built
# the words without them). _without 14, new with its 2 blank lines (its line and docstring 4; each cut made where its
# words stand once as words of their own, with the blank beside a word taken out whole, 7; its return 1). _fed 10, new
# with its 2 blank lines (its line and docstring 4; the whole line for what xargs hands and a function's own words 2;
# the word and each assignment or loop of a variable it names 2). _hook_skips 32 (its docstring 2; each reading of the
# line's variables 3; a command the line builds as it runs 5; git's dashed command and its subcommand 2; git's own
# command judged once the line's variables are read, on the PATH git gets, 2; the command's own words in front 1; the
# alias's name 1; whether the line's words are its own 1; a shell alias's findings with no cuts 1; a word it cannot read
# where git reads its subcommand, or an option fed by text that spells a skip, 5; the flag's cuts 1; the setters 1; a
# key or a count it cannot read 1; the folder named as one it cannot read where it holds for that 1; the cuts of a hooks
# folder's setting 1; the include route 1; the cuts of the line as written 3). check_hook_skip 6 (its docstring 1; the
# line rebuilt, shown only whole, 2; what to do 4 and the message 5, in place of its 6).
# Its review round 2 (R2-1, a recorded read-only line: awk's -v r="$r $ref" read as a shell assignment left `$ref` where
# git reads its subcommand), each 1 more: _hook_skips keeps a reading's unreadable subcommand only where the line as
# written has one too.
# Guard hardening H3 and H4 (review round 1 of 5.25.1, 2026-11-18: a message's own invite block under a rule, dated
# ahead, lost its proposed time to the quoted-header rule, so it went with no calendar read; and Outlook's reply header,
# under a top border with no <hr> and no marker, kept its Sent time, so the reply waited for one), each 14 more, all in
# guards.py. _sent_by_now 10, new, with its 2 blank lines (its line and docstring 5; the years, the day, the first clock
# time and now 1; the first moment the line can name 1; the answer, a date it cannot read judged by its year, 1).
# DRAWN_RULE 1 (<hr>, or a div or p whose style draws a solid top border, its value read for 40 characters at most). The
# quoted-header section's comment 3 (H3 and H4). _quoted_headers_out asks DRAWN_RULE for a rule, and _sent_by_now for a
# dated header and for a reply's attribution, in its lines.
# H3 and H4's review round 1 (2026-12-02: a real header whose date is in numbers waited for a calendar read all year, an
# attribution dated ahead was joined to the next line, and an invite block shared a run with a real header after it),
# each 2 more, all in guards.py. _sent_by_now 2: its docstring 1 (the latest day, a numeric date read both ways), and a
# numeric date's two readings, written as dates _days reads, 1. _quoted_headers_out judges each Date and Sent line of a
# run, and lets the first whole attribution decide, in its lines.
# Guard hardening H14 (synthesis-ecosystem-engineering's probes of 2026-12-01 on 5.36.0: `muse mcp add ... --user` wrote
# Muse's user settings and `claude plugin disable` and `muse plugins reject` ran with no code, every word of a `claude`,
# `codex`, `muse` or `gh` command read as a prompt; H7's probe found the desktop app's settings tools passing too), each
# 444 more. synthesis/guards.py 440: the section on a harness's own command 411 (its comment 14: the probe, the rule,
# what needs no code; HARNESS_TREES 25, each CLI's subcommands as its own help lists them; HARNESS_VALUED 19, the
# options that take a value; what a change there does 3; HARNESS_CHANGES 63, each subcommand that changes a harness,
# what it does and where; HARNESS_AS_IS, HARNESS_SESSIONS, HARNESS_QUIET, HARNESS_HOMES, CODEX_INERT, MUSE_INERT,
# GH_PROGRAMS and PLAIN_PROGRAMS 13; _harness 20, the harness a command runs by its name, its npm package, `$(which
# ...)` or where its path leads; _harness_options 15; _harness_verbs 14; _harness_places 18, where each change lands;
# _moved_home 23 and _real_homes 8, the folder a harness takes its settings from, moved by the command's environment,
# `env -u` and `env -i` read as they act; _settings_given 15, Claude Code's --settings read as JSON or from its file;
# _harness_session 73, each way a session it starts runs without the guard or with code of its own, and the session with
# no tool to act with; _gh_change 23, a shell alias, an extension, an editor, pager or browser; _harness_change 38;
# DESKTOP_SETTINGS 8, APP_ADDED 3 and check_desktop_setting 16, the desktop app's settings tools; each function with its
# 2 blank lines); _bare 10 and CODEX_SANDBOX_VALUED 2, the command `codex sandbox` runs, in the folder -C names;
# _settings_hold 5, the hold saying what a harness's command does and the files it reaches past that; _self_grant 5;
# _installs 3 (`codex update` and `claude upgrade`, and none asked for its help); _check 2; STARTERS and
# check_self_grant 1 each; PROMPTED, SETTINGS_SAID and _reached change in their lines. synthesis/paths.py 4:
# harness_settings, each Claude home's state file, which holds its MCP servers (its docstring 2, the variable 1, its
# list on two lines 1).
# H14's review round 1 (F1 to F7, F13 and F14: Claude Code's own variables for bare, safe and restricted mode and for
# plugin folders, a Python file that starts the command, a TOML comment after a Codex hooks setting, an unquoted
# variable that names a harness, which zsh keeps whole, a subcommand after a double dash, Codex's --yolo, a kept or
# copied binary, a test home given as $PWD or for Muse, and a hold that named a program the command did not change),
# each 133 more, all in guards.py. _resolved 14, a reading that keeps an unquoted value whole where zsh may run the
# text, beside the one bash and sh split, its value built in full first (kept, 8 with its blank line); _whole_uses 27,
# new with its 2 blank lines, which uses zsh keeps whole, read by the lexer (comments, heredocs, substitutions, zsh -c,
# a heredoc zsh reads, eval); _self_grant 6, the commands a Python file that names a harness starts read as `-c`'s are
# (3) and the shell that reads a script it runs (3); CLAUDE_VARIABLES 13, Claude Code's variables that stand for held
# flags, with when each acts; HARNESS_HOMES 1 (Muse's data folder beside its settings) and HARNESS_NAMED 2 with its
# comment; _harness_copy 34, new with its 2 blank lines (a harness program, a file in a folder its installer keeps, a
# copy by its size and the digests of its ends, node running a harness package's script), for which _harness gives 1
# back; _harness_env 12, new with its 2 blank lines, the variables a command is given, which _moved_home now reads, 6
# fewer (`$PWD` as the folder it runs in, one of a harness's folders at a time); _real_homes 1; _settings_elsewhere 9,
# new with its 2 blank lines, a test home for each folder a change touches; _toml_scalar 8, new with its 2 blank lines;
# _harness_session 8, Claude Code's variables and each folder moved; _harness_verbs 5, read past Claude Code's double
# dash. check_self_grant, _reached, _harness_change, _gh_change, HARNESS_CHANGES and the Codex flags change in their
# lines.
# H14's review round 2 (R2-1 to R2-5: a test home reached through a `for` list item with a space, a helper function's
# "$@" or zsh's ${=args}; the principal's eval tool, which names ~/.claude.json only to read it, and its runner, whose
# judge module starts Codex; a line whose prefix of variables or list of paths doubled its readings; a home given to one
# command alone; a home spelled in capitals), each 113 more, all in guards.py. _resolved 5, a `for` list split as the
# shell splits it and the zsh reading made only for a value that is one path; USED reads ${=name} in its line;
# check_self_grant 2, the real home's reading beside the given one where only a command is given HOME, and HOME_SET 3
# with its comment, an assignment that sets it for the shell; _self_grant 8, a protected file a Python program's own
# text only reads is none it is proven against (5), and only the files that start a harness by name are read for the
# commands they start, once a call where no argument reaches them (3); _reads_only 46, new with its 2 blank lines, which
# tells a file only read from the program's syntax, and _starts_harness 29, new with its 2 blank lines, which tells a
# file that starts a harness by name, each read once a call; _function_calls 15, new with its 2 blank lines, CALL_WORD 1
# and _harness_change 3, a function's words as each call hands them; _real_homes 1, homes compared as the file system
# compares them, which _settings_elsewhere and _harness_session do in their lines.
# 5.41.0 joins guard-hardening's set (H13, H3/H4 and H14, each itemized above, on main 5.39.0 at core 28,711 and
# plugin 61,218: core 983 more, plugin 983 more) with A55 and A47/A54 on 5.40.0: core 28,792 + 983 = 29,775, plugin
# 61,570 + 983 = 62,553, measured the same.
# A59 (a finding of the guard-hardening design read: a hold an approved update gave a guest stayed the agent's own in the
# holds ledger, which records a hold as guest-less for good, and would move to today with notifications off and no
# code), each 72 more, all in guards.py. _own_hold 13: its docstring 4 (the guard's own record says the rest), and 9 for its 1
# return: the record asked only of a hold the call names, each hold's first place as the ledger dates it, and no write
# naming the hold or one day of it. EVENT_ID 1, the one reading of an event's id field for the record and _own_hold.
# _guests_file 4, _guests_given 25 and _note_guests 14, new with their 2 blank lines each: the sealed record's path, its
# reading (begun when it holds no line; every line read, or nothing is shown; the ids, and the moment before which no
# hold can be shown to have none) and its appends, a line in each write. _gives_guests 10, new with its 2 blank lines: a
# calendar write that names a guest, recorded once it is let through. _connector 2 (its docstring 1, the call 1);
# _check_mcp 2 (an approved command whose calendar call it cannot read); _invited_today 1 (the ledger and the record
# asked only of a move that may land today).
# A59's review round 1 (a null guest field read as a guest list, the record begun late and its start set by any line, a
# hold made with guests, one kept under one day's id of a series given guests) and the principal's ruling of 2026-12-02
# (a change that removes guests from a meeting waits for his code), each 118 more: guards.py 116, sends.py 2. guards.py:
# _fields 7 in place of _keys 6, 1, and GUEST_LIST 1 with its 2 blank lines, 3 (a guest field is a guest list only when
# it holds a list, finding 1); _gives_guests 11 (the record begun at the first calendar write, finding 3; a create's
# windows, finding 4); _guests_given 7 (start lines and unnamed writes alone set the start, and a record with none raises,
# finding 5; a create's window lines) and _note_guests 1 (a start line first where the record holds nothing); _own_hold 7
# (each hold's windows, and the series of a hold kept under one day's id, finding 6); new with their 2 blank lines,
# _made_with_guests 8, _makes 6, _window 9, _zones 14 (from _invited_today, 7 fewer) and _instant 13, and END_KEYS 1 with
# _starts 1 (the ends); for the ruling, REMOVES 1, _taken 13 and _removes 17, new with their 2 blank lines, _sends 2 and
# _judged_send 8 (a code of its own, which no window or batch covers, and its words). sends.py: _unspendable 2 (a batch
# refuses a write that takes people off a meeting).
# The principal's ruling of 2026-12-02 on deletes (deleting a meeting that has guests waits for his code), each 23 more:
# guards.py 22, sends.py 1. guards.py: CALENDAR_DELETE 1 with its 2 blank lines, 3, and _deletes 9, new with its 2, 11
# (a delete or cancel of an existing event, whatever its notifications and tool); _own_hold 3 (asked for a delete: the
# holds the ledger still holds, named by their id or one day's, every event the call names among them; its docstring 2);
# _judged_send 5 (the delete's words; its code, kept from a window and a batch, in its lines). sends.py: _unspendable 1
# (a batch refuses a delete).
# A59's review round 2 (a script osascript ran that wrote to the Calendar app went with no code; a create in the same
# second as a place was dropped), each 22 more, all in guards.py: the Calendar app's writes 16 (their comment 3,
# CALENDAR_APPS 1, OSA_CALENDAR 2 and OSA_DELETES 1, each script language's verbs, and OSA_CALENDAR_SAYS 9, the rulings'
# words); _osa_judge 4 (a readable script that names Calendar or iCal and writes, on a channel of its own); _own_hold 1
# (a create up to a second past the place's date, its comment; placed + 1 in its line); check_outgoing 1 (its hold leads
# with the script's words; no send window for them, in its line).
# Guard hardening H1-F8 (the guard git audit of 2026-12-02: the guard's own git started a program a checkout's or the
# user's git configuration names while it judged a call, in the PR gate's tag check and object reads, the deploy date
# check and the session-start snapshot), each 279 more. synthesis/gitrun.py 110, new: the one way the judging path starts
# git (its docstring 23; its two imports with their blank lines 4; SWITCHES, KEPT, QUIET, NO_CONFIG, ASKED, GIVEN on two
# lines, READS, OWN, CONFIG_READS, CONFIG_WRITES, GREP_SHUT, GREP_VALUES and TAG_OPTIONS 14; OFFLINE 3 with the 2 blank
# lines after it; Refused 4; refused 37, each subcommand's reading forms, the network call's and a git directory of its
# own's; environment 12; run 13). synthesis/checkout.py 153: its docstring 3 and two imports 2; SETTINGS 3 and DAY 3,
# less the 2 blank lines that followed INTEGRATION; _ask 11, _plain 13, _journal 7, _age 8, _store 31 (a store per
# checkout, begun anew each turn, with what has run out swept), _stores 6, _quoted 4, _own 41 (a git directory of its
# own: the checkout's settings, HEAD, its index with its times, its excludes and a split index's other half), _status 10
# and _forget_old 14, each new with its 2 blank lines; _kept 47, new, the snapshot's work moved out of snapshot, 38 fewer,
# with the store and the ref written there; _changes 3 fewer, _run 1, _staged_commit 5 fewer and _tree_commit 5 fewer (the
# look's index and folder in place of copies and a temporary folder), index_set 2 fewer (its git through _plain), show 4
# (every store, read in a look of its own). synthesis/guards.py 12: _run_git 3 and release_checkout 2 (a docstring line
# each and gitrun's import), TAGS_ASKED 3, new with its 2 blank lines, _remote_tags 1 and _gated_push 1 (each gated
# repository the push reaches asked on GitHub), and the comment above GIT_PROGRAMS 2; SYNTHESIS_WRITES names the
# checkout's, the doctor's and the CLI's writers anew in its lines. synthesis/review.py 4: _offline keeps the tag check
# offline (gitrun.OFFLINE). synthesis/sends.py and synthesis/doctor.py none: _origin through gitrun, and the doctor's
# reads of a claimed checkout through checkout._plain, in their lines. Core 29,775 + 279 = 30,054, plugin 62,553 + 279
# = 62,832, measured the same.
# H1-F6 merged with main 5.41.0, each 1 more: check_codex_managed_hooks' docstring keeps A47's wording (the user-level
# declaration setup writes runs nowhere beside the managed hooks) with H1-F6's sentence on an older release's copy.
# H1-F6's review round 1, F2, each 1 more: check_claude_fail_closed's docstring names the managed hooks in Codex's
# requirements beside setup's declaration. With H1-F6's two paragraphs above 5.40.0's (2, then 23): core
# 29,775 + 2 + 23 + 1 + 1 = 29,802, plugin 62,553 + 2 + 23 + 1 + 1 = 62,580.
# Then the plugin 217 more, for the operations seat's request of 2026-12-02 (A60): its real close and day-start could not be
# registered, since the travel check took a walk block's end for the arrival its Arrive line put 15 minutes before it, had
# no way to record the principal's own walk to a host's lunch, read only a host's venue-only location while the street
# stood in the principal's own return block, and could pass an elapsed day only by writing past events again; the core is
# as it was (29,775). synthesis-chief-of-staff's travel_check.py 179: the docstring 10 (the Arrive line's cushion, the
# venue's address, the `local` walks, `--now` and the elapsed registration); the fnmatch import 1; CUSHION 2 and ROUGHLY 1;
# plain 3, out of place, whose own count is the same; clock 6 and arrives 28 (the Arrive line read as the planned arrival
# only where it states its cushion, held to its block: one exact time, inside the block, the cushion coming to the start
# or the block's end, a block whose line arrives before the start ending by it, or none read and why), with the three
# functions' 6 blank lines; arranged 16 (the `local` list beside
# `arranged` 4; each walk held to its words, its start read as a time, 12); judge 100: the clock 9 (`--now`, read as a
# date and time, its day against `--today`, and the start of `--today` or the clock without it); principal 1, me 3 and
# busy 4 (the principal by the read's flag or an address or pattern, as slot_check reads them, and the entries that hold
# the principal's time); spans 1; a block's title and organizer 1; addressed 24 (a venue's street from the principal's own
# block for the event, the venue's name followed by its street, two streets settling nothing, each block not taken said);
# leg 7 and close 13 (each planned fact with its evidence, and an event whose travel is over registered as planned, its
# gaps not established, no arrival or attendance claimed); the 5 blank lines between the five; the address said first,
# the day's end and the event's walk 1; the travel said twice 3; the walk 16 (each way's local minutes and its fit beside
# every entry that holds the principal's time, each said, and its registration); the other paths' close 1; the venue's
# address 4; the arrival from the block's Arrive line, and `arrive`, 5; the blocks' close 1; the unmatched walks 1. main 6
# (`--now` 1; the elapsed events, their gaps and `ahead` in the summary 5; the ELAPSED label and each `not established`
# line in their lines). synthesis-daily-rituals' ritual_state.py 38: the docstring 3; now 2 and _past 9 (an elapsed event
# read as the check writes one: no lacks, its moment, each planned fact with its evidence, each gap in words), with their
# 4 blank lines; travel 20 (its docstring 2; _past asked of each event 1; a claimed arrival or attendance and a trip still
# ahead of the registrar's clock each refused, by name, 9; a clean outcome over facts not established refused 6; `ahead`
# and the elapsed count said 2; the counts kept, and the outcome handed in, in their lines). Measured: core 29,775, plugin
# 62,553 + 217 = 62,770.
# Then the plugin 42 more, all in travel_check.py, for A60's review round 1 (2026-12-02), item by item; the core is as it
# was. Item 1, 5: SPAN 2 (a cushion, a duration or a distance, never part of a street); addressed 3 (its docstring 1; the
# venue's name read as words 1; the street read only after that name and its comma, in place of any number after it, 1).
# Item 2, 2: TIMED 1 (a clock time with a word after it, which CLOCK, the guard's, does not read); arrives 1 (its
# docstring 1; the end kept where no cushion is stated, no time is given or the time is the end, a line fewer; the rule
# said in its refusal 1). Item 3, 1: RANGE (a span of times); ROUGHLY's new words and the whole line searched in their
# lines. Item 4, 5: a walk measured to a place the event has left, covering nothing and said, 4; its place in `local` 1.
# Item 5, 3: close's docstring 1 (the morning a finding is about) and the two mornings kept as `pending` 2; close's
# `until` in its lines. Item 6, 6: two walks for one event and start, and two rides for one way, each refused 3.
# Item 7, 19: confirmation 9 with its 2 blank lines (a real day written YYYY-MM-DD, no later than the day the check
# runs, and words of where); the day the check runs 1; a ride's confirmed line held to it 1; a walk's `confirmed` and
# `measured` held 1, and its refusal's words 1; the walk's evidence naming them 2; the docstring's two record forms 2.
# Item 8, 1: the docstring's exit codes. Measured: core 29,775, plugin 62,770 + 42 = 62,812.
# Then the plugin 9 more, all in travel_check.py, for A60's review round 2 (2026-12-02), item by item; the core is as it
# was. Item 1, 1: the line's times read with any that is the meeting's start left out, on a line of their own. Item 2,
# 1: clock's docstring (a time with no am or pm read as the morning's and the evening's); the readings that fall inside
# the block found in 2 lines, in place of the 3 that found one hour's. Item 3, 1: OR_SO (an approximate word right after
# the time); ROUGHLY read only before it, and RANGE with nothing but the dash, in their lines. Item 4, 5: TYPES 3 (a
# street's type words); ROAD 2 (a house number, its name and its type); SPAN's street-type lookahead and the street
# held to ROAD, in their lines. A ride's refused confirmation named in its refusal 1. Measured: core 29,775, plugin
# 62,812 + 9 = 62,821.
# Guard hardening H1-F4 (2026-11-29: a scheduled catch-all purge waited three days on one IMAP connection that had gone
# silent, since the engine opened it with no timeout; each run also opened rules.yaml, which a purge never uses, and took
# its fallback password from a path of its own), core 7 more and plugin 63 more, on main 5.42.0 at core 30,010 and
# plugin 62,788: core 30,017, plugin 62,851. synthesis/sandbox.py 7: SEALED_FILES 4 (its comment 3: the files beside the synthesis home that a
# program run with full access reads, a list F5b-4 extends); sealed() 2 (its docstring 1, its list built from
# SEALED_FILES 1); probes 1, each such file opened to write with nothing written. The inbox engine's scripts/_lib.py 53:
# its docstring 1 (rules.yaml read on first use); SECRET_PATH 2, the fallback password beside the loaded config;
# _load_yaml 7 (its docstring 2, a file that cannot be read 2, one that holds no mapping 2, the mapping returned, {} for
# an empty file, 1); RULES and CLASS 1 fewer, the manifest kept by rules(); rules() 10, new with its 2 blank lines;
# IMAP_TIMEOUT 6 (its comment 3 and 2 blank lines); _Bounded 19, new with its 2 blank lines, imaplib's TLS connection
# whose open, read, readline and send end the run with one line on a timeout; _answered 9, new with its 2 blank lines.
# icloud_plan.py, icloud_apply.py and icloud_tail.py 1 each, the manifest read before they connect; icloud_census.py
# moves its read there in its lines.
# H1-F4's fix round 1 (its review round 1: R1, a sealed file's folder could be moved under this repository's own Seatbelt
# model and no probe tried it, taken with H1-F7's F7-4; R2, a connect macOS gives up on at 75 s ended in a traceback on
# Python 3.9; R4, a named pipe as the fallback password held the run; R7, the password file a probe made stayed until the
# probes ended), core 7 more and plugin 16 more: core 30,017 + 7 = 30,024, plugin 62,851 + 16 = 62,867.
# synthesis/sandbox.py 7: probes 6 (its docstring 1, naming the folder moves; each sealed file's folder moved aside and
# back where approvals hold, never the home folder, one not there skipped, 3; what the password-file probes made removed
# at once 2); writable() 1, its docstring naming the probe that checks its premise. The inbox engine's scripts/_lib.py 9:
# get_password 6 (the file opened without waiting 2, the open on a line of its own in a try; one that cannot be opened 2;
# one that is no regular file 2); IMAP_TIMEOUT's comment 1 (a whole TLS record must arrive within it); _answered 2 (its
# docstring 1, and the system's give-up told apart from IMAP_TIMEOUT 1); errno and stat imported in their line.
# A61 (a calendar write by Zapier's write action, or by a curl, wget or HTTPie write to a calendar's web API, went under a
# send window or a batch, and none was recorded), each 50 more: guards.py 36, sends.py 14. guards.py: CALENDAR_WORDS 2
# and _zapier_calendar 11, new with their 2 blank lines each, 17 (a Zapier write whose app names a calendar, or whose
# names name an event, meeting, attendee, booking or appointment); _judged_send 11 (its own kind, kept from a batch and a
# window, recorded when let through, its label and its words); WEB_CALENDAR 4 (the web write's words, as the AppleScript's
# are said); check_outgoing 4 (a calendar web write said as what it does, and every calendar write it lets through
# recorded). sends.py: CALENDAR_PATH 5 with its comment, and _calendar_url 4, new with their 2 blank lines each, 13 (a
# web call that names a calendar's API, made the calendar channel in command_send's own line); _unspendable 1 (a batch
# refuses a Zapier calendar write).
# A61's review round 1 (a post to an address a variable of the line holds, and curl's short options run together, were
# read as no send at all; a write to an address the guard cannot read; a line held for a time let its calendar write
# through unrecorded), each 54 more: sends.py 49, guards.py 5. sends.py: the client tables 13 (their comment 3, TAKES 1,
# LONG_TAKES 8, HTTPIE 1: each client's options that take an argument); _web_parts 35 and _web_call 15, new with their 2
# blank lines each, 54 (each option's argument set aside as its client reads it, the addresses it names, and the call's
# kind: none, web or calendar); _web_write 10 and _calendar_url 4 gone with their 2 blank lines each, 18 fewer.
# guards.py: check_outgoing 5 (the line's own variables 1; each reading, curl's -K file read with it, judged and the
# worst kept 1 more; on the send-time path the calendar write recorded 2 and named 1); _zapier_calendar's label from its
# tool name, in its line.
# A61's review round 2 (a token the line takes from a command refused the message; --form-string no body; an HTTPie or xh
# option the tables missed hid the method; a filled-in address on a written host, this machine's included, held as a
# calendar's), each 15 more: sends.py 14, guards.py 1. sends.py: LONG_TAKES 4 (curl's options 2, HTTPie's and xh's 2);
# CALENDAR_HOST 2 (the hosts whose unread path may be a calendar's); _web_parts 2 (any --data… or --form… option a body
# 1; a method word read before the first word that parses as an address 1); _web_call 6 (each address judged by what of
# it the shell leaves written: its host kept, this machine's MCP server left to its own judge). guards.py: check_outgoing
# 1 (the message read from the words as written, its comment).
# A56 (a release declared Codex's hooks with its own copy's setup, the release before's, so a change to the declaration
# landed one release late), the plugin's 25 more, none in the core: release.py 14, setup.py 11. release.py:
# installed_codex_hooks 15, new with its 2 blank lines, 17 (the installed runtime's setup run in a process of its own, and
# what it declares or why it could not); main 3 fewer (the declaration asked of it, in place of the old try). setup.py:
# main 11 (the codex-hooks command and its --plugin-root, 2, and its dispatch before anything else is asked, 9).
# A56's review round 1 (a child that started and failed named as one that could not start, one that printed nothing
# counted as declared, a hooks.json setup could not read ending in a traceback), the plugin's 8 more: release.py 4,
# setup.py 4. release.py: installed_codex_hooks 2 (each failure named as it failed, and an empty answer declaring
# nothing); its stage in the module docstring 1; DOCTOR_SECONDS's comment 1 (the declaration held to the same bound).
# setup.py: main 3 (an unreadable or undecodable hooks.json a refusal on one line); the usage block 1 (codex-hooks).
# The learning send guard's L3, its first part (2026-12-02): synthesis-voice-learning 1.0.0, a skill of its own, whose
# three scripts add 1,608 to the plugin; the core is unchanged. scripts/voice_harvest.py 1,008: its docstring, the
# imports with the one-line refusal where no runtime is beside it, and the constants (the hold's code and refusal, the
# fields that carry no prose, the plan, marker, link and transcript patterns) 88; the small readers 116 (Refused, the
# hold's code, a call's words, his typed words and quoted lines, the ledger's summary as the guard writes it, times, a
# call's input as an object, its conversation, a point's id, a draft tool, a sender's name); Records 120 (the config,
# the send records read only, the Slack transcripts by TS and channel, routing); the guarded sessions 249 (Codex's own
# calls, the test for a session worth reading whole, one reading for main and sub-agent sessions, one point per
# version, the reasons a version is kept out, the call a held script showed, the sends that ran, the text a code let
# through, a session's point and its response); batches 39; plans, transcripts and drafts folders 223 (Markdown files,
# fences, sent markers, pairing with the reason each miss is counted under, routing, plan drafts read before any is
# paired, file times, git versions, drafts-folder chains); the harvest 141 (rule origins, the harvest, the principal's
# addresses, the report, the write that adds and replaces by id); main 32. scripts/voice_codex.py 423: its docstring and
# constants 32; the tokenizer 130 (escapes, regular expressions, strings and templates); the literal reader 131; the
# bindings 83 (a name bound once, assigned, changed in a part, a const list's names, parameters); calls 47.
# scripts/voice_gmail.py 177: its docstring and constants 34; the thread reader 31; his own words to the quoted history
# 19; pairing 56 (the thread a draft is in, the read through the connector, the pair); completing the points 29; the
# connector 8. Measured: plugin 62,553 + 1,608 = 64,161.
# Its review round 1 (2026-12-02), 156 more, all in the skill's scripts; the core is unchanged. voice_harvest.py 127:
# the docstring and constants 11 (the responses asked again once an approval could not be backed and left unresolved
# until his sent message shows, a point moved to the unit it now belongs to, the units the config names, exit 2's one
# line; where a hold begins in Claude Code's, Codex's and the messages sender's words, the wordings that tell each kind
# of hold, a pasted prompt's marks and length); Partial 7, a write that stopped partway, new with its 2 blank lines,
# and Refused 3 fewer; holds 15, each hold of a result with its code and kind, new, and hold_code 1 fewer; pasted 6,
# new; _key 12, a conversation's key with an email's subject where it starts a thread of its own, new; _answers 11, the
# holds and sends right after each prompt, new; _held 5, one version for each of a script's holds, in order;
# _harvest_session 1 and _ran 1, a ledger line taking only the call whose words give its summary; _recover 6 fewer, the
# order path gone; _session_point 6, his words kept, or a pointer with its reason, the unbacked hold's re-ask and a draft
# tool's point waiting for what he sent; _batch_points 2, a draft spent from a batch; _origins 3 and harvest 3, a file
# that is no JSON named, with its line; write 30, every unit's files checked before any is written, a point moved or
# withdrawn, an emptied month removed, every file's text made first and a stop partway reported; _replace 5, nothing
# left beside a file that failed; _where 8, an error's type and place, never its words, new; main 11, --write refused
# without the config's knowledge_roots and each failure's exit. voice_codex.py 11: calls split in two, _calls 42 and
# calls 16, so a reader that fails on any script names each call with no text rather than raise. voice_gmail.py 18: the
# docstring and constants 8 (only the thread its own call names, a message counted as sent only where his sent mail
# holds it, the listing's and Message-ID's patterns); own_words 1 fewer, the forwarded-message markers in its pattern;
# _when 5, an ISO time as well; is_draft 2, only a draft the guard released; thread_of 10 fewer, the subject search gone,
# and _shown_at 7 fewer with it; in_sent 10, a message of his found in his sent mail by its Message-ID, new; pair 5,
# exactly one such message after the draft, from his addresses or the draft's own account; complete 6, a sent-mail
# search that fails counted. Measured: plugin 64,161 + 156 = 64,317.
# Then core and plugin each 2 more: install.STABLE_SKILL_SCRIPTS 1, the runtime carries synthesis-voice-learning, so
# the harvester, which reads the sealed send records, runs from the runtime's copy as its Procedure names it, the one
# copy the guard lets run with no code; guards.NO_HELP 1, its two modules, voice_codex.py and voice_gmail.py, which the
# harvester imports and which are no script, answer no help request. Measured: core 29,775 + 2 = 29,777, plugin
# 64,317 + 2 = 64,319.
# Its review round 2 (2026-12-02), 50 more, all in the skill's scripts; the core is unchanged. voice_harvest.py 34:
# _key 5 fewer, a conversation whatever its subject; _digest 4, a call's digest, new, for the rule that a hold or send of
# another call to the same people does not take the place of a version whose own call went later (_session_point 3
# more for it, as many fewer in its rule for his words, which keeps a prompt's text only where what followed goes on
# with the version and with no conversation of another unit, and names why it keeps a pointer); Records 10, two roots
# that share a folder name refused 5, and route's docstring 3 and 2 lines more, an account that names a workspace
# deciding and a Slack channel no single root holds left unrouted, never the session's unit; _placed 9, a held or sent
# call's conversation and unit, new; _local 12, this Mac's own connector address, new with its 2 blank lines; main 4,
# --gmail refused unless local. voice_gmail.py 16: pairs 24, each message of his that his sent mail holds paired with
# the last draft released before it, new; _paired 13, the pairing itself, moved out of pair, which is 17 fewer, now
# pairs for one draft; complete 4 fewer, each thread read once for all its drafts. Measured: plugin 64,319 + 50 = 64,369.
# Then the plugin 706 more for the operations seat's report of 2026-12-02 (A62): a Monday plan named an overlap between a
# Wednesday workshop and the principal's standing 1:1 in prose, both stayed on the calendar, and the Wednesday brief read
# "nothing open" for the missed meeting; the core is as it was (30,010). synthesis-chief-of-staff's conflicts.py 602, new,
# each function with its 2 blank lines: the shebang and docstring 26 (what a conflict is, its record, its close on evidence,
# missed and its dispositions, the four commands and the exit codes); the imports 13 (6 of the standard library, the
# bytecode guard and the scripts' folder ahead of occurrences and slot_check, and 2 blank lines); the constants 7 (the
# refusals' name, stop, LIVE, the actions each side allows, STEPS and the head words, after a blank line); notice_of 8 (the
# principal's minimum notice, a number of hours or refused); context 7; reopens 8 (whether a conflict seen starts an
# episode: none yet, the last closed on a change read back with its overlap back, or settled and now at another time;
# another Mac's sight of one still open is the same episode); fold 14 (each conflict's episodes, each with its proposals,
# steps and what the calendar showed, another Mac's detection of an open one joining it, and the scans); names 5; side_of 17 (one meeting of a conflict, its copies,
# people and what the principal can do: move or cancel their own, decline another's or ask its organizer); overlap 8;
# now_of 5; read_after 18 (a read made at or after the overlap began that holds both meetings: one the scan is given, or a
# whole read the inventory recorded since, since an unchanged read is recorded once a day); detect 23 (each conflict of a
# meeting the principal accepted or organizes, not over, recorded once, and again only when reopens says so; a
# look-alike left to reconcile); progress 8 (proposed, approved, offered, sent); consent_of 21
# (each person a change asks: confirmed after the change, by a reply or in a change request, declined, carried over or
# awaiting); owed_by 7; judge 75 (the conflict as it stands: missed on a read after the start, applied on a change read back
# with what it owes, settled on consent, on each side's disposition or on the principal's words, open, late or a gap, and
# each observation not yet recorded); disposition 34 (a side of a missed overlap: attended or let go, or its replacement
# through its stages, found on the calendar at its time with each person it owes); span 4; plan_of 8; said 33 (what it
# waits for, and the one line a brief carries); inventory 8 (the mark a scan covers, and the latest whole read); report
# 25 (the conflicts, the calendars that leave them unknown, and whether the last scan covers the inventory); scan 26 (the
# reads it is given, each detection and observation appended under the lock, and a scan entry when the inventory moved);
# chosen 11; checked 33 (the slot check over the reads given, the moving meeting's copies and what was declined or cancelled
# left out; a refusal, an entry in the way or a time outside working hours is no alternative); propose 38 (the side and
# action each meeting allows, a passed occurrence declined or cancelled by no one, a new time ahead and checked); step 29
# (each step with its evidence, attended and let-go only for a side of a missed overlap, a reply only from a person the
# change asks, the same step twice recorded once); text 25; main 45; the closing guard 13. synthesis-daily-rituals'
# ritual_state.py 68: the docstring 5; COS 1; _plans 9 with its 2 blank lines, 11, less choices' 4 (its plan-finding lines
# and the two of its docstring now _plans'), 7; conflicts 52 with its 2 blank lines, 54 (the setting held to a readiness
# folder from a fixed place; the ledger read through conflicts.py show at the registrar's clock; a scan that does not cover
# the inventory, or an inventory not read on the record's day, refused; each unsettled conflict carried in the day's plan
# by its id, with its disposition, read again after its start, and, missed, each side's disposition under way, or refused
# by name; a clean outcome past a decision deadline nobody met or over a calendar not read refused; its line); cmd_record 1.
# meeting_briefs.py 22: the docstring's conflict lines 2 (the exit codes in their line); conflicts_of 10 with its 2 blank
# lines, 12; judge 5 (the conflicts read with the brief records, and each BRIEF entry's own); report 3 (the BRIEF line's
# conflict, each conflict's line, the count in the summary); main's exit code in its line. synthesis-meeting-prep's
# brief.py 14: the ledger's import 1; prep 3 (the conflicts handed in, its docstring, the conflict as what keeps it open);
# conflicts_of 5 with its 2 blank lines, 7 (the ledger read once a run); assemble 1 (the meeting's own conflicts, in the
# principal's brief only); lines_of 2 (the Conflict row, first). ROWS and assemble's view and prep lines in their lines.
# Measured: core 30,010, plugin 63,056 + 706 = 63,762.
# Then the plugin 47 more for A62's review round 1 (2026-12-02), item by item; the core is as it was (30,010).
# conflicts.py 43. Blocker 1, checked 6: an entry at exactly the slot's hours refused, which the slot check takes for the
# slot itself (its search 2, its refusal 3), and its docstring 1. Blocker 2, consent_of 2 (a reply counted only while the
# meeting stands at its proposal's time 1, its docstring 1) and judge 1 (the settled line names where the moved meeting
# stands now). Should-fix E, disposition 2 (a replacement whose time passed off the calendar is late, said with what
# settles it) and judge 1 (the conflict late with it). Should-fix F, step 6 (the side named binds a step to that meeting's
# latest proposal; without one a step is refused while a replacement stands for each side). Blocker 4, inventory 2 (the
# latest whole read tried, failed or not, beside the latest read, 1; its docstring 1) and report 1 (`attempted`
# reported). Should-fix D, through 10 with its 2 blank lines, 12 (the end of a past day in the principal's zone, or none
# for today), report 4 (a past day judged by the conflicts and reads known by its end, as of then, 3, and the clock it is
# judged by 1) and main 2 (show's --through, and the report it asks for). Should-fix S and M, said 4 (a stale conflict's
# line says to read the day again 2; whom each missed side owes 1; the owner closing the applied and missed lines 1).
# occurrences.py 1: entries' docstring (`upto`, the entries made before it; the filter, and fold's bound, in their lines).
# ritual_state.py 3: should-fix D, --through asked for a day before the registrar's own 1; blocker 3, a side still owed
# holding back a clean record alone, named in its refusal and in the line (4), less the 3 it took among what refuses
# outright, 1; should-fix E, a late missed conflict's refusal naming its wait 1. Should-fix G (a given read's read_at, or
# none, in scan and read_after) and blocker 4's record (the read tried) take no line of their own; C is the reference's.
# Measured: core 30,010, plugin 63,762 + 47 = 63,809.
# Then the plugin 9 more for A62's review round 2 (2026-12-02), item by item; the core is as it was (30,010).
# ritual_state.py 8. The blocker, conflicts 6: what refuses outright on the record's own day, a missing recommended
# disposition and a read only before a passed start, gathered as one list in the 3 lines that refused them (0), then
# refused outright today or, for a past day judged by its end, held back from a clean outcome alone 4 (the branch 1, its
# collection 1, `else` 1, today's refusal 1); each named in the clean refusal 1 and in the line, `by that day's end`, 1.
# The module's docstring 1 and conflicts' docstring 1 (a past day's close records partial over the two). R8, the stale
# read's refusal names `read_at` and why, in its lines. conflicts.py 1: R8, said's stale brief line names `read_at` 1.
# Measured: core 30,010, plugin 63,809 + 9 = 63,818.
# 5.44.0 carries A56, L3 and A62 onto 5.43.0: the core 30,449 + 2 (L3's carried skill and its NO_HELP names) = 30,451,
# and the plugin 63,560 + 33 (A56) + 1,816 (L3, measured on 5.41.0 as 62,553 to 64,369) + 762 (A62: 706, 47 and 9 above)
# = 66,171.
# A63 was measured against the feature base before 5.44.0 landed. Its itemized additions follow.
# Then the plugin 133 more, all in synthesis-meeting-prep's brief.py, for the operations seat's report of 2026-12-02 (A63):
# a draft reply answered a question about every new order across both ordering systems, and one about the full archive in
# two named applications, with a pilot date for one team and an index date, so the requester would have asked again; the
# core is as it was (30,010). The docstring 3: the A63 sentence 1, the item's usage 1 (the day asked, the relay and what
# it asks about) and the fact's 1 (an answer's outcome and what it covers); REFUSE among the status's labels, in their
# lines. day 6 with its 2 blank lines, 8 (a day given as YYYY-MM-DD, kept as a day: the day asked, an answer's date and
# the next date to settle it); on 3 with its 2 blank lines, 5 (a day with its weekday, as the brief says it); folded 3
# with its 2 blank lines, 5 (words compared with case and spacing aside). item 6: the day asked read, and refused when
# after today, 3; the request's day asked and the decision maker it was relayed from 2; the population, systems and
# proof 1; the inferred item's refusal and the request's, in their lines. fact 3: its answer's outcome read 1, the
# record's fields 1 and what it clears 1. outcome 21 with its 2 blank lines, 23, new: the docstring 3; a date beside an
# undated answer's details refused 2; what it sets 4 and clears 2 (restating the outcome restates the label); the record
# as it would stand 1; undated without its owner, missing evidence and next date refused 3, those without undated 2, and
# what an answer covers without its outcome 2; its def and return 2. reach 1: a send or share refused when its pack, or
# an unwritten pack's recipients, would read an answer that cannot stand; its out-of-date check, from the same standing,
# in its lines. judged 5: the docstring 1; whole asked of the item 1; the keys of what an item asks about 1; answered by
# the full outcome, dated, 1; the refusals and what keeps it open first in its why 1; the facts weighed and its result,
# in their lines. whole 40 with its 2 blank lines, 42, new: the docstring 5; what is asked and the answers, and none for
# an item with neither, 4; the parts, one for each system named, 1; each fact that gives no outcome under a question that
# names its scope refused, since it would be read as the answer, 2; each answer's systems, the parts it covers and how it
# covers less 6; less, unlabelled, refused 2, a full answer labelled interim refused 3, an interim milestone listed 2,
# and a full answer given its parts 3; each part with two full answers or none refused 7; the full answers 1, each
# undated one with its owner, missing evidence and next date 2, and its result 1; its def 1. unsettled 3 with its 2 blank
# lines, 5 (an undated outcome's owner, missing evidence and next date); told 8 with its 2 blank lines, 10 (a fact as the
# brief and a room's pack say it: an answer labelled, with what it covers and its date, or undated); narrower 5 with its 2
# blank lines, 7 (a brief or reply that would answer less than was asked refused: its first answer, and how many more).
# assemble 3: each item its readers see an answer of judged, one hidden from them included, 2; the refusals the view
# holds 1. write 1 (refused before it writes); status 1 (each brief's refusals); status_text 1 (a REFUSE line each; an
# OPEN line for the others, in its line). main 4: the fact's new options 1 and its two switches 2; the exit code, 1 also
# for a refusal, wrapped 1. A room's pack's answers by question, the full outcome first, and the evidence's labels, in
# their lines. Measured: core 30,010, plugin 63,762 + 133 = 63,895.
# Then the plugin 58 more, all in brief.py, for A63's review round 1 (2026-12-02), item by item; the core is as it was
# (30,010). Blocker 1, 8: assemble 1 fewer (the items its readers see first, a fact shown only with its question, and each
# of those items judged, 1 line in place of 2); judged 1 (whether it names its scope, and its full outcome's facts);
# covered 3 with its 2 blank lines, 5 (what an item asks about or an answer covers), for which told gives 1 back;
# room_block 4 (its docstring 2; each question's row in the loop over the questions, in place of the agenda and the two
# sections; the line saying a scoped question has no full outcome yet 1; its facts beneath it ranked, the full outcome
# first, then each interim milestone, then the evidence, 2 lines in place of 1). Blocker 2, 17: fact 7 (its item read 1;
# a population, systems or proof the item does not record refused 4; an interim milestone under an item that names no
# scope refused 2); judged 2 (an undated fact answers nothing); whole run only for a scoped item, in its lines; asks 3 with
# its 2 blank lines, 5; told 3 (its docstring 1; under an item that names no scope, a fact with its date, or undated, 2).
# Blocker 3, 2 fewer: whole's refusal of a fact with no outcome, gone; told's evidence label in its line. Blocker 4, 8:
# item 1 (its systems once each, case and spacing aside); fact 7 (the record read on a line of its own 1; the fact as it
# would stand 1; the answer check over the item's other answers 1; the parts it would give twice 1; a second full outcome
# for a part refused, naming the fact to restate, 3); whole's parts and their facts in its result, in its line. S1, 4:
# whole's refusals each one line longer, saying how to clear them (a narrower answer restated with --interim; the label
# that clears only with its outcome restated; the one that stands restated; the coverage words a missing full outcome
# carries). S2, 13: PLACEHOLDER 2; outcome 7 (its docstring 1; a placeholder owner or missing evidence refused 3; the next
# date read, and refused before today, 3; ctx in its signature and the date in its sets, in their lines); status 2 (each
# undated outcome whose next date has passed); status_text 2 (a LAPSED line each); main's exit code, 1 for a lapsed
# outcome too, in its line. S5, 10: DIMS 1; item 8 (the record, the coverage given and the systems given read 1; what it
# holds 1; --names-none over a recorded scope refused 2; an asked item with neither refused 3; names_none in its record,
# the subject on a line of its own, 1); main 1 (--names-none); names_none among judged's keys, in its line. Measured: core
# 30,010, plugin 63,895 + 58 = 63,953.
# A63 reply evidence, 16 additional lines in brief.py: 11 for the shared check of fact kind and supporting source
# including its two separating lines, 1 to pass sources when considering a second fact, 1 to retain the qualifying
# milestones, 1 to label dated evidence in briefs and replies, and 2 to handle undated status once. Core stays at 30,010.
# On the released base the same 207 lines give 66,171 + 207 = 66,378; core remains at 30,451.
# A65 adds 22 net lines to travel_check.py: 5 validate optional agenda evidence, 6 net index clock and date-only spans,
# and 11 net resolve the named program, report every independent conflict and retain its evidence. Core is unchanged.
# The two changes together add 207 + 22 = 229 lines to 66,171.
# R8: sharing the guard's compile-on-use pattern helper costs 5 net lines: 16 in patterns.py,
# 13 removed from guards.py and one import each in approvals.py and sends.py. Core 30,456, plugin 66,478.
# C9: doctor.py adds 6 net lines to select the desktop command for an initialized desktop profile:
# 1 to keep the candidates, 2 for the DeepSeek check and local import, 3 for the profile check, reason and ordering.
# C9 adds 12 net lines in hook.py: 6 for unbound startup and its local warning, 2 for the send-window notice,
# and 4 to keep directed mail unread until the DeepSeek session has a project.
# Python identifier handling adds 116 lines for the source reader and 14 for its use by the guard.
# A68 adds 66 lines to the core and plugin. Image attributes and the PNG signature take 29 including
# their spacing, HTML rendering 3, passing image references through the message check 4, matching attachments
# and their MIME types 21, checking inline base64 3, checking the staged file while hashing 5, and the send path 1.
# Scoped project checkpoints add 78 net lines: 5 in the CLI, 44 to resolve claimed project records and read back
# their published contents, 16 to select only their commits during integration, and 13 to retain native workspace changes.
# Claude workspace evidence adds 19 lines in sessions.py: six select the owning session and an existing
# record, nine compare and attach its reported directory and mode, and four separate the original record reader.
# A71 adds 85 core lines. The CLI adds 19 to select and show a workspace history with
# citations and to explain unavailable evidence. Session reading adds 66 net lines to stream
# archive rows, recognize a Claude desktop record's owner, project write-target paths and
# show only directory and permission observations in the order they occurred.
# The doctor's process-priority probe adds ten lines for a bounded read, refused or invalid results and
# a warning that reports the measured latency when the operating system cannot return a priority.
# Hook status adds 16 lines in doctor.py: four carry affected event keys and format the public report,
# seven retain the affected declarations and trust differences, and five select the saved waiting list.
# The archived workspace comparison adds 21 lines to sessions for record selection, comparison and its result,
# and 15 net to the CLI for the option, invalid selections, exit status and text or JSON output.
# The doctor adds two lines to distinguish incomplete version reports and twelve to read and name
# each DeepSeek profile's package version alongside its existing file and registration checks.
# Resumed workspace history adds 78 net session lines for archive identity, legacy directories,
# qualified citations, chronological comparison and the synced chat ID, and 6 CLI lines for these results.
# Three lines keep per-event waiting details on the hook check and its public result iterable as a triple.
# Selected checkpoint publication adds ten net lines in integrate.py. Two recognize a complete prior
# publication, and eight identify and apply the owned suffix whose selected input is already upstream.
# 23 installer lines identify, retain and archive earlier repair copies under the install lock,
# including checking that the archive directory is usable before the active runtime switches.
# Test and task runner discovery, bounded project reads and nested task inspection add 1847 core lines.
# The doctor adds 70 net lines to track its three kinds of independent probe groups, close them
# when its supervising session stops, and avoid recording approval state after interruption.
# One net schema line distinguishes the legacy Codex parser. The doctor's 93 net lines identify
# registered editor builds, read their native CLI manifests, report uncertainty, and check every
# known client's version before issuing a legacy-only upgrade warning.
# Workspace comparison adds three session lines to return the two recorded directories on request.
# Seven CLI lines validate that option, document it, and render the two paths with control characters escaped.
# Five guard lines distinguish browser selection results and fifteen share input parsing so ordinary clicks
# need one fresh tab read. Three match the Muse call's name and ID. Thirteen carry its origin on a sender ticket.
# R1.1/R1.4: two CLI lines select the existing session once and expose an explicit local checkpoint refresh.
# R1.1: 23 lines read the exact regular checkpoint blob and bound its labeled fields.
# Five lines pin the comparison to one fetched commit and include it on explicit refresh.
# A71 adds 19 lines to integrate.py. Eighteen explain a mixed commit, name the revisions and count the
# selected differences on refusal, including an unavailable Git read. One connects that report to the existing refusal.
# Older Claude archives add 36 lines in sessions.py for matching a native event to its original citation,
# appending its workspace observations and keeping local-only records private; three CLI lines explain the rebuild.
# Three lines in sync read existing metadata and remove a previously copied Claude export cursor.
# Four lines select unchanged local Claude archives during ordinary sync. The other 34 find existing
# published metadata, preserve unrelated work, retry an interrupted correction and commit only the affected file.
# The hourly fetch retains both ends of a long diagnostic after removing remote user information.
# Monthly archive sync adds 4 lines for generated segment names, 14 to read the two Git states,
# 6 for literal path lists of any length, 16 to commit only this writer's files, and 21 to protect edits and history.
# Independent monthly-sync review adds 97 lines. Two imports and one Git-call line support a private index.
# Five lines report Git failures, four compute the generated blob, 18 reconcile an interrupted commit,
# and 41 verify and commit the prepared tree with ordinary hooks. This replaces the four-line path-only helper.
# Two workspace lines and one cursor line connect the transaction. Rendering gains 21 lines for fresh status,
# verified ownership across retries and complete file replacements. Six lines separate the added functions.
# Eight net guard lines resolve protected directories for the commands that use them and reuse each directory's membership in that reading.
# Early help in eight inbox commands adds 52 script lines and removes two lines from the core help inventory.
# Plist output operands and their shell directory bindings add 175 lines to both measured totals.
# Upload review adds 23 lines to name each local file and destination and bound incidental connector text.
CORE_BUDGET = 34914
# A63 final review adds 19 net lines: 4 share the locked append and 1 locks the fact decision,
# 14 enforce the requested kind, a complete source, retained coverage and their status explanations.
# A65 review adds 54 net lines: 47 in travel_check for occurrence identity, independent bookings and complete reads,
# and 7 in slot_check to retain the precision needed at the boundaries of a walk.
# Private travel associations add 98 net lines to travel_check.py. Two document the input, seven form the occurrence
# key, and 20 validate the private records. Indexing and binding the saved rows uses 22. Fourteen check the host and
# personal reservation and competing directions, 28 check and explain the selected travel legs, and five retain the evidence.
# Reviewed delivery adds 162 non-test lines in the correspondence skill: compare the selected draft, account and
# message revision, bind a Slack share to the approved PDF and its allocated ID, verify a provider readback, and
# print a private capture's status or fingerprint without sending or opening a grant.
# A69 and A70 add 337 lines for readback of original provider responses. Gmail uses 139: 23 for
# account-bound reads and MIME identity, 36 for a paginated Sent search, 56 for the three sender
# outcomes, and 24 for imports, installation integrity, documentation and spacing. Slack uses 183: 13 for response fields
# and timestamps, 27 for file identity and bytes, 28 for rendered text, 62 for conversation pages,
# 28 for matching the reviewed post, and 25 for imports, documentation and spacing. The existing
# verifier adds 15 lines to select the provider, route private inputs and prevent bytecode writes.
# The workspace-history CLI and reader add the same 85 lines to the whole plugin.
# Codex onboarding adds 64 lines to setup: 16 for the pinned-ref preflight, 12 to verify the installed tag,
# 4 net to share hook-file checks, 22 net to preview the effective ref and read the installed folder,
# 2 to run the preflight before installation, and 8 blank lines between functions.
# The same priority handling adds ten lines to the plugin.
# The whole plugin includes those same 16 doctor lines.
# The same 36 lines implement the comparison throughout the plugin.
# The plugin includes the same fourteen lines for client and profile version reports.
# The whole plugin includes the same 84 lines for multi-rollout workspace recovery.
# The plugin includes the same three doctor lines.
# The plugin includes the same ten lines for selected project records.
# The 23 installer lines above, 9 onboarding lines to retain the runtime on client refusal,
# and 31 to recognize, back up and remove the exact switch records from the previous installer.
# The plugin includes the same 1847 added core lines.
# The same 70 doctor lines and 24 net release lines start the isolated process group, wait with
# a deadline, clean up on interruption and collect its report without waiting on inherited pipes.
# The same 94 lines belong to the core and the whole plugin.
# The same ten workspace lines are included in the complete plugin.
# The whole plugin includes the same thirty-six browser, calendar and sender lines.
# The whole plugin includes those 28 core lines and 21 correspondence lines for fixed reason
# labels and optional output explaining a provider readback.
# The correspondence verifier adds 38 net lines for staging validation, shared header and attachment
# identity checks, and a private CLI result naming the evidence the sender will need after dispatch.
# DeepSeek setup adds 90 lines. Archive creation and package identity add 21; tarball publication
# is two shorter. Per-profile registration and archive comparisons add 19. Completing an update
# and removing profiles under the install lock add 61; their entry points shrink by 21. The six
# new function boundaries account for the remaining 12 blank lines.
# Validating every explicit client adds 16 onboarding lines for the shared argument parser, setup's required
# client, the release tool's empty selection and the adapter diagnostic. Release uses the same parser.
# Travel evidence adds 32 lines: ten validate named mirror references, eleven check the live
# occurrence and title policy, nine retain verified copies or report gaps, and two skip working-location status.
# Travel review adds 16 lines: six share the availability-title preference in slot_check, two import
# it in occurrences, and travel_check adds eight net for reading the cited calendar and detecting links in a booking.
# The same 19 handoff lines are included in the plugin count.
# The same 39 archive recovery and help lines are included in the plugin count.
# The same three cursor-cleanup lines are included in the plugin count.
# The same 38 ordinary-sync lines are included in the plugin count.
# The same fetch diagnostic line ships in the plugin.
# The same 61 monthly archive sync lines are included in the plugin count.
# The 97 lines for verified archive publication and retry recovery also ship in the plugin.
# The whole plugin includes the same eight guard lines.
# The plugin includes the same 23 upload review lines.
# The writing skill adds 77 lines for its standalone editorial prompt: 17 for shared inputs and authorship labels,
# 29 to select the article, assignment and source, 13 to verify and return the pinned rubric, and 18 for the CLI.
# Travel adds 15 net lines to identify the linked booking covering each walk and report other overlaps.
# Travel adds five net lines to validate copies across both source lists and verify each against its named busy booking.
# Four travel lines recognize the calendar product link (two) and check the complete credit (two).
# The weekly profile review adds 121 lines: 35 for runtime discovery and inputs, 23 for tab dispositions,
# 43 for the Friday schedule, full profile read and next action, and 20 for the command and its errors.
PLUGIN_BUDGET = 72148


def _lines(files):
    return sum(len(f.read_text(encoding="utf-8").splitlines()) for f in files)


# The filename grammar accounts for 515 lines and its shell reader integration for another 137.
FILENAME_SOURCE_LINES = 515 + 137
# An explicit property-list command path must identify Apple's utility before its options can establish a read.
PLIST_IDENTITY_LINES = 18
# Six lines separate variable substitution from filename readings; one spells out when to mark a directory-stack word.
SHELL_READING_LINES = 7
CORE_BUDGET += FILENAME_SOURCE_LINES + PLIST_IDENTITY_LINES + SHELL_READING_LINES
PLUGIN_BUDGET += FILENAME_SOURCE_LINES + PLIST_IDENTITY_LINES + SHELL_READING_LINES
# Shared tab use adds 177 lines for native lifetimes, profile binding, private holds and close reservations, 20 for its CLI,
# nine for reminders to the owning chat and one for its guard writer inventory. The weekly review adds 23.
CORE_BUDGET += 177 + 20 + 9 + 1
PLUGIN_BUDGET += 177 + 20 + 9 + 1 + 23
# Two installer lines load the hook from the compiled runtime on every event.
CORE_BUDGET += 2
PLUGIN_BUDGET += 2
# Short correspondence adds 24 lines for imports, fields and private JSON reads, 33 for validating the current
# draft and audience, seven for one recipient's visible copy and 28 for checking all readings. Its CLI adds 19.
CORE_BUDGET += 92 + 19
PLUGIN_BUDGET += 92 + 19
# Messages adds 31 lines for reading the editorial evidence, matching text, route and audience, and passing the
# two inputs through its CLI and both send paths. The repository's shared synthetic reading fixture adds 28.
PLUGIN_BUDGET += 31 + 28
# A source-grounded revision adds 14 lines to bind the original, requested edit and retained facts to supporting
# phrases, and 12 to check that each reader cites the evidence for each fact in a passage they actually received.
CORE_BUDGET += 26
PLUGIN_BUDGET += 26
# Slack staging adds 13 lines for the transport phase and inputs, 13 to match the slot, URL digest and
# uploaded bytes, eight to form the observed share and four to select the proper provider readback.
PLUGIN_BUDGET += 13 + 13 + 8 + 4
# Shared office visits add 75 lines to associate the two calendar legs and use their times.
# Recording a partial day adds 36 lines to verify the dated plan and carry its open issues.
PLUGIN_BUDGET += 75 + 36
# Filed correspondence adds seven CLI lines for the readback option and its scope.
# The reader adds three imports, two dispatch lines and eighteen lines to compare the file and report its digest.
CORE_BUDGET += 7 + 23
PLUGIN_BUDGET += 7 + 23
# Checkpoint ownership adds four lines for the shared log open, seven each for opening before Git and reporting a
# failed receipt afterward, and five for the index editor. The old append loses two lines and the new functions add six separators.
CORE_BUDGET += 27
PLUGIN_BUDGET += 27

# Approval decisions add 216 lines for first presentation, verified submission time, session ownership,
# withdrawal, showing outstanding decisions, delayed native records and one atomic dispatch. The CLI adds five
# for the status view, DeepSeek four for the earliest eligible answer, the guard four for the issuing chat and
# constrained release arguments, and the hook twelve for the native confirmation and per-code acknowledgment.
APPROVAL_POLICY_LINES = 216 + 5 + 4 + 4 + 12
CORE_BUDGET += APPROVAL_POLICY_LINES
# The release owner adds 25 lines to parse, display and enforce the approved tree and last start at the remote write.
PLUGIN_BUDGET += APPROVAL_POLICY_LINES + 25
# Travel planning adds 126 shared lines for sourced durations, trip validity, elapsed time and next-meeting setup.
# The booking checker adds 47 net lines to read both routes and reserve preparation. The calendar checker adds
# 41 net lines to apply them to scheduled blocks and walks, report their evidence and retain an outstanding conflict.
# One core line registers the imported travel module among libraries without a command-line entry point.
CORE_BUDGET += 1
PLUGIN_BUDGET += 126 + 47 + 41 + 1

# Guard-owned send reviews add 57 approval-store lines for expiring draft inputs, binding them to the
# chat and excluding old shell approvals. The CLI adds 11 to route the review and bind preparation.
# The guard adds 16 for the installed launcher's preview, the state writer one for compact storage,
# and sends adds 35 to validate the prepared scope and present the exact contents for approval.
SEND_REVIEW_LINES = 57 + 11 + 16 + 1 + 35
CORE_BUDGET += SEND_REVIEW_LINES
PLUGIN_BUDGET += SEND_REVIEW_LINES
# One line selects the questions for a reader with no prior conversation. Two lines give the existing
# synthetic sender fixture its first-contact reading when it exercises a later stage of delivery.
CORE_BUDGET += 1
PLUGIN_BUDGET += 1 + 2

# Assignment delivery adds 184 lines for the sender's record, inbox readback and acknowledgment.
# The board adds 12 for routing and the CLI 26 for registering a handoff and showing its receipt.
# The common Stop hook adds 11 for unfinished deliveries and the writer inventory adds one.
ASSIGNMENT_RECEIPT_LINES = 184 + 12 + 26 + 11 + 1
CORE_BUDGET += ASSIGNMENT_RECEIPT_LINES
PLUGIN_BUDGET += ASSIGNMENT_RECEIPT_LINES

# Checking a saved brief against its named project and destination receipt adds 42 assignment
# lines. Turn completion adds 17 lines for one revision and a visible unresolved status,
# replacing the 11 lines that checked registered assignments only on the first reply.
CORE_BUDGET += 42 + 17 - 11
PLUGIN_BUDGET += 42 + 17 - 11

# The sweep adds seven lines to plan conversation discovery and show it before targeted reads.
# Ten shared watermark lines give a newly discovered mailbox or conversation its own backfill window.
PLUGIN_BUDGET += 7 + 10

# Slack discovery uses one URL import, seven lines for explicit exclusions, 22 to verify and
# deduplicate workspace message links, and two options for direct and group conversations.
PLUGIN_BUDGET += 1 + 7 + 22 + 2

# The sweep adds 11 lines to enumerate each configured inbox and verify its workspace.
# Five lines in each browser reader expose the declaration already used by its own plan.
PLUGIN_BUDGET += 11 + 5 + 5

# The daily recorder adds 16 lines to read the workday in a plan title and four to check it before writing history.
PLUGIN_BUDGET += 16 + 4

# Sixteen sweep lines identify open and resolved correspondence sections and keep each bold numbered action with its details.
PLUGIN_BUDGET += 16

# Sender verification adds seven approval-store lines, five guard lines and 111 sender lines.
# The prompt hook passes the native sender context with no net increase in its line count.
SENDER_CONTEXT_LINES = 7 + 5 + 111
CORE_BUDGET += SENDER_CONTEXT_LINES
PLUGIN_BUDGET += SENDER_CONTEXT_LINES

# One guard line passes the originating hook context. Two path lines refuse shell fallback during preview.
CORE_BUDGET += 1 + 2
PLUGIN_BUDGET += 1 + 2

# Travel uses 37 lines to identify return copies, retain independent overlaps and honor an agreed overnight stop.
# Five route-timing lines distinguish a missing setup duration from an explicitly immediate start.
PLUGIN_BUDGET += 37 + 5

# Nine lines declare and document the shared Messages sender fixture, including its import and spacing.
# Eight model the sender process and keep the real process table available to system tests.
PLUGIN_BUDGET += 9 + 8

# Workspace restore adds one import, 19 lines for exclusive publication, two for symlink refusal,
# three for checking working-tree status, and two net for private staging and reporting retained clones.
PLUGIN_BUDGET += 1 + 19 + 2 + 3 + 2

# The transcript reader adds eight lines for provider-qualified identifiers and eight net
# lines to bound the header read, stop at the record body and keep every Google source.
# Four lines distinguish front matter from the separator before the meeting body.
PLUGIN_BUDGET += 8 + 8 + 4

# Nine lines retain the active meeting headers and exclude dated backups. Twenty-four
# identify a standalone export or read back every filed portion. Four fingerprint the
# fetched source, and four return the readback before an ordinary fetch writes a file.
PLUGIN_BUDGET += 9 + 24 + 4 + 4

# The Google reader adds 103 net lines to register the reviewed set atomically, check each
# member on a named fetch and hold the sweep at an incomplete filing. The shared verifier
# adds 30 net lines for exact saved hashes and short passages checked against primary text.
PLUGIN_BUDGET += 103 + 30

# Repository sync adds two lines to include the colliding paths from Git, five to handle a refused
# fast-forward and protect branches held in other worktrees, and one to display the reason.
PLUGIN_BUDGET += 2 + 5 + 1

# The Day Sweep receipt lists each warning after a partial record. The ledger keeps only counts and paths for these gaps.
PLUGIN_BUDGET += 2

# Workspace restore reads the published inventory even if local work keeps the knowledge checkout behind.
# workspace.py: obtain only the published configuration 15, manage the temporary read and its source 7
# (including the context import), refuse a linked manifest 2.
PLUGIN_BUDGET += 15 + 7 + 2

# Delivery planning. autopilot.py adds group selection and the held-state check (30),
# wait and turn-end guidance (12 net), and the startup hold (2 net). The CLI adds
# the cycle's ready work reminder (4) and one line to the wake instruction.
DELIVERY_LINES = 30 + 12 + 2
CORE_BUDGET += DELIVERY_LINES
PLUGIN_BUDGET += DELIVERY_LINES + 4 + 1

# Transcript coverage. Verify nonblank lines and intervals (26 net), read the
# mapping (2), validate coverage and the selected files (14), pass the CLI inputs
# (1). The importer checks previous receipts (2), restores ranges (4) and records them (1).
PLUGIN_BUDGET += 26 + 2 + 14 + 1 + 2 + 4 + 1

# decay_sweep.py recognizes follow-through headings when checking undated commitments (1).
PLUGIN_BUDGET += 1

# Parallel checkpoints. project.py derives the writer and note (13), reads and explains the role (23),
# checks claim scope (34), verifies ownership and transfers on immutable commits (34) and shows it on resume (5).
# board.py checks before moving claims (2), cli.py offers the key (5), integrate.py verifies the complete
# postimage (10), pins the local tip (2 net) and checks the writer on each push attempt (4).
PARALLEL_RECORDS = 13 + 23 + 34 + 34 + 5 + 2 + 5 + 10 + 2 + 4
CORE_BUDGET += PARALLEL_RECORDS
PLUGIN_BUDGET += PARALLEL_RECORDS

# Apply the same project writer rule to ordinary git commits. commit_check.py bounds the reads of
# HEAD and the proposed index (7 net), project.py checks identity (2) and parses either Git source
# (2 net including the shared path loop), integrate.py supplies its pinned revision reader (4).
CORE_BUDGET += 7 + 2 + 2 + 4
PLUGIN_BUDGET += 7 + 2 + 2 + 4

# project.py covers all existing contribution names (1) and protects them on first assignment (2).
CORE_BUDGET += 3
PLUGIN_BUDGET += 3

# integrate.py resolves the claims once per handoff attempt (3) and each candidate file once per comparison (4).
CORE_BUDGET += 3 + 4
PLUGIN_BUDGET += 3 + 4

# autopilot.py shares group and priority recognition (18), replaces the first-group walk (-1), counts
# incoming requests (6), reads active rows and distinct trees (35) and compares scope and capacity (37).
# project.py summarizes a bounded local backlog (33) on either explicit resume path (5), outside the hook.
CORE_BUDGET += 18 - 1 + 6 + 35 + 37 + 33 + 5
# autopilot_cli.py reads the decision (6), reports intake (5), updates wake instructions (1) and adds options (6).
PLUGIN_BUDGET += 18 - 1 + 6 + 35 + 37 + 33 + 5 + 6 + 5 + 1 + 6

# tab_use.py records a handoff in the task release transaction (4) and reports protected pages
# with or without other readers (6). cli.py adds the action (1). weekly_tabs.py checks handoffs
# and live protection flags before considering a close (4).
CORE_BUDGET += 4 + 6 + 1
PLUGIN_BUDGET += 4 + 6 + 1 + 4

# tab_use.py recovers reviews for the opener when the last reader leaves (6),
# distinguishes retired identities from verified closes (4), checks ownership
# before retirement (4) and verifies that the original browser lifetime ended (2).
CORE_BUDGET += 6 + 4 + 4 + 2
PLUGIN_BUDGET += 6 + 4 + 4 + 2

# tab_use.py keeps pending calls (2), defines outcomes (5), pairs native results in one scan (33),
# checks the selected local profile and agent (36) and applies receipts in one transaction (50).
# hook.py reconciles at startup (3), isolates reader failures (12) and observes permitted calls (4).
CORE_BUDGET += 2 + 5 + 33 + 36 + 50 + 3 + 12 + 4
PLUGIN_BUDGET += 2 + 5 + 33 + 36 + 50 + 3 + 12 + 4

# tab_use.py persists an empty ledger on first refusal (2), selects local page actions (23),
# identifies each active reader (8 minus one replaced line), rechecks the route (4) and
# takes the whole batch's holds under the reservation lock (13). hook.py passes the targets
# and blocks a failed hold (6), explaining a conflict before tool use (3).
CORE_BUDGET += 2 + 23 + 8 - 1 + 4 + 13 + 6 + 3
PLUGIN_BUDGET += 2 + 23 + 8 - 1 + 4 + 13 + 6 + 3

# tab_use.py binds a fresh read to a reservation (6), shares the native caller check (3)
# and identifies the opening chat and its pending reservation (17). weekly_tabs.py shares
# protection flags and timeout handling (4), selects a single task and validates its
# evidence (10), then checks the live browser and chooses the next action (20).
CORE_BUDGET += 6 + 3 + 17
PLUGIN_BUDGET += 6 + 3 + 17 + 4 + 10 + 20

# board.py checks the stored sender, body and message identity (8), distinguishes project
# and session inboxes (7), and verifies the current recipient (8). cli.py stops before a
# wake and identifies the uncertain receipt instead of reporting success (3 net).
CORE_BUDGET += 8 + 7 + 8 + 3
PLUGIN_BUDGET += 8 + 7 + 8 + 3

# day_sweep.py documents the action check (1), counts the original list (25), compares
# request IDs with the plan and verifies unchanged inputs (48), and exposes the command
# and outcomes (15 net). decay_sweep.py shares action blocks and parsing errors (8 net).
PLUGIN_BUDGET += 1 + 25 + 48 + 15 + 8

# tab_use.py shares inventory identity checks (21), verifies disappearance in
# the same profile and browser lifetime (26), checks the reservation under lock
# (3) and routes the final read (3 net). cli.py accepts that read (1).
# weekly_tabs.py replaces its own inventory parser with the shared one (-15 net).
CORE_BUDGET += 21 + 26 + 3 + 3 + 1
PLUGIN_BUDGET += 21 + 26 + 3 + 3 + 1 - 15

# day_sweep.py checks request expectations (4), compares states (3) and exposes both (3).
# Slack preflight.py indexes conversation metadata (17), checks Enterprise host, type
# and workspace (14) and accepts the context file (2 net). verify_transcripts.py separates
# earlier speech and notes headings (10) and explains exact vs structural reads (4 net).
# fetch-meeting.py tracks provider IDs (4), checks the reviewed digest on registration and
# repeat reads (4), checks identity and conflicting headers (8 net), records the binding (2) and
# exposes the reviewed digest (3).
PLUGIN_BUDGET += 4 + 3 + 3 + 17 + 14 + 2 + 10 + 4 + 4 + 4 + 8 + 2 + 3

# project.py compares the complete project trees before counting unmatched commits (11 net),
# checks unpublished branches while keeping dirty worktrees visible (5 net), and distinguishes
# the fetched role and local changes in the resume brief (5 net).
CORE_BUDGET += 11 + 5 + 5
PLUGIN_BUDGET += 11 + 5 + 5

# Board and repository review share one claim comparison and reject unreadable claims on checkout updates (3 net).
# integrate.py checks the Git operation (3), branch (3), affected paths (4), peer claims (10),
# and the final branch and tip with ignored-file protection on fast-forward (3).
CORE_BUDGET += 3 + 3 + 3 + 4 + 10 + 3
PLUGIN_BUDGET += 3 + 3 + 3 + 4 + 10 + 3

# project.py locates a shared project snapshot (15), identifies the committed
# differences (8), and keeps the fetched role and local edits visible on resume (5).
CORE_BUDGET += 15 + 8 + 5
PLUGIN_BUDGET += 15 + 8 + 5

# doctor.py matches the declared and reported Muse hooks by ID and plugin (6 net),
# and separates disabled hooks from approvals (2). review.py names the individual
# review panel (1). setup.py inspects the updated plugin (10), reports the result
# and next action (8), and shares the result across both install paths (-1 net).
CORE_BUDGET += 6 + 2 + 1
PLUGIN_BUDGET += 6 + 2 + 1 + 10 + 8 - 1

# doctor.py reads the folder mode once to report the group and other permissions separately (1 net).
CORE_BUDGET += 1
PLUGIN_BUDGET += 1

# tab_use.py checks the normal and popup window lists (5), reconciles their
# identities (3) and returns only a checked inventory (1 net). weekly_tabs.py
# requires the popup count before a weekend review can be skipped (1 net).
CORE_BUDGET += 5 + 3 + 1
PLUGIN_BUDGET += 5 + 3 + 1 + 1

# assignments.py recognizes a list of project addresses and named projects
# (11 net). Per-destination readback and outstanding notices add 5 net.
CORE_BUDGET += 11 + 5
PLUGIN_BUDGET += 11 + 5

# Slack preflight checks a single complete workspace response (14), verifies
# organization sharing and the owner's routing choice (10), and passes that
# evidence from the command to each discovered conversation (4).
PLUGIN_BUDGET += 14 + 10 + 4

# board.py recognizes a silent owner's exact plan under the claim lock (3).
# autopilot_cli.py serializes the owner check and transfer (5), verifies the
# source and rolls back a new claim on failure before notifying the owner (10 net).
CORE_BUDGET += 3
PLUGIN_BUDGET += 3 + 5 + 10

# Linked worktrees select ordinary paths before checkout and preserve interrupted
# work (140). The doctor and worktree command share the temp directory test (7 net).
# Landing checks changed paths against reserved settings before moving HEAD (7).
# Match case variants of the reserved filenames in Git's sparse selection (3).
CORE_BUDGET += 140 + 7 + 7 + 3
PLUGIN_BUDGET += 140 + 7 + 7 + 3

# Share the reserved-path check between landing and workspace restore (4 net).
# Verify the checkout root (8), inspect and pin a restore to one branch and
# commit (18), check existing seeds and publish first setup without replacement
# (50), and share setup errors between the CLI and its workspace module (2).
CORE_BUDGET += 4
PLUGIN_BUDGET += 4 + 8 + 18 + 50 + 2

# Report an interrupted close to its reserving chat (10). Weekly review checks
# the live reservation, date and page state (8 net), detects a missing target
# (4) and requires an identifiable control in the same browser lifetime (5).
CORE_BUDGET += 10
PLUGIN_BUDGET += 10 + 8 + 4 + 5

# verify_transcripts.py accounts for verbatim lines across recordings. Mark exact
# saved intervals (4), pass the coverage map (2), join per-source results and check
# the shared file hashes and remaining gaps (33), parse paired inputs (6 net)
# and identify the extent of each check in JSON and text output (6 net).
PLUGIN_BUDGET += 4 + 2 + 33 + 6 + 6

# day_sweep.py checks the reader's independent request count before matching
# IDs (5), accepts one total across all lists (2) and labels partial checks (3).
PLUGIN_BUDGET += 5 + 2 + 3

# workspace.py organization enrollment replaces the previous 31 lines. Keep
# staging private and verify the checkout (16), check Git results and local
# state (11), bind origin and commit to the inspected paths and manifest (19),
# then recheck, apply and publish without replacing a destination (13).
PLUGIN_BUDGET += 16 + 11 + 19 + 13 - 31

# board.py shares the assignment receipt header (6). hook.py selects a complete
# prefix of the inbox (3 net) and records reads after output (4 net). cli.py
# records each local (2 net) and carried (1 net) message after output succeeds.
CORE_BUDGET += 6 + 3 + 4 + 2 + 1
PLUGIN_BUDGET += 6 + 3 + 4 + 2 + 1

# day_sweep.py checks the original weekday and date with an optional clock (16
# including the import). Read one source deadline per ID (8), check the saved
# field (8), return structured results (3), accept the option (2) and report
# differences with an unsuccessful exit (6 net).
PLUGIN_BUDGET += 16 + 8 + 8 + 3 + 2 + 6

# workspace.py checks the declared branches and their upstreams (41), previews
# and repairs a clean checkout (20 net), verifies branches in a staged clone
# (14 net), validates the published list (6 net) and applies it to the
# knowledge checkout itself (4 net). No core change.
PLUGIN_BUDGET += 41 + 20 + 14 + 6 + 4

# worktree.py shares the first checkout and its hook with new clones (5 net).
# workspace.py verifies the initial checkout (10), selects the published
# configuration for preview (14 net) and skips reserved workspace links (4).
CORE_BUDGET += 5
PLUGIN_BUDGET += 5 + 10 + 14 + 4

# workspace.py carries checkout outcomes through skips and failures (13 net),
# marks incomplete manifests (3), gates workspace links (3) and checks all
# organization sources before activation (20). setup.py reports failure (3).
PLUGIN_BUDGET += 13 + 3 + 3 + 20 + 3

# fetch-meeting.py scopes saved records to the account (3 net), shares the
# export rendering and preserves the original fetch date (21 net), checks each
# declared source once (15 net), reports verification, review and bookmark
# holds (8 net), and describes the content reads in command help (1).
PLUGIN_BUDGET += 3 + 21 + 15 + 8 + 1


# day_sweep.py shares plan parsing and checks prior IDs and fields (46 net),
# counts carried entries separately from new sources (14), checks saved
# details and reports gaps (4), and exposes the option and summary (7).
PLUGIN_BUDGET += 46 + 14 + 4 + 7


# day_sweep.py recognizes conversation links and navigation (23 net), collects
# source references on each entry (6), compares them across both plans (3),
# checks requests and resolutions (4), and reports review gaps (2 JSON, 4 CLI).
PLUGIN_BUDGET += 23 + 6 + 3 + 4 + 2 + 4


# tab_use.py requires one lifetime with visible controls (8), selects only
# released pages (4), checks absence and the live process and returns one ID
# (7 including spacing). weekly_tabs.py routes that identity for reservation (4).
CORE_BUDGET += 8 + 4 + 7
PLUGIN_BUDGET += 8 + 4 + 7 + 4


# day_sweep.py retains role values (1 net), reads the independent review (25),
# checks carried roles (4), selects one file (3), checks type and identity (3 + 4),
# associates each entry (2), compares both roles and flags unknowns (8),
# exposes the option (2), and reports coverage and discrepancies (2 + 2 net).
PLUGIN_BUDGET += 1 + 25 + 4 + 3 + 3 + 4 + 2 + 8 + 2 + 2 + 2


# D5 selected handoffs. project.py checks the live session against a strict board
# (9), confirms the project and selected paths (10), compares claims and reports
# missing or occupied files together (11) and separates the helper (2). Its caller
# replaces three per-file lines with three for the batch. integrate.py repeats the
# check before pushes from a clean checkout (5) or the original branch (4).
CORE_BUDGET += 9 + 10 + 11 + 2 + 5 + 4
PLUGIN_BUDGET += 9 + 10 + 11 + 2 + 5 + 4


# H15. approvals.py reads the issuer, original deadline and answer marker for
# display (12), then shows the deadline for a direct request (1 net). guards.py
# waits for a grouped call's final code (3). hook.py separates current replies
# from retained evidence before presenting a recovery card (2 net).
CORE_BUDGET += 12 + 1 + 3 + 2
PLUGIN_BUDGET += 12 + 1 + 3 + 2

# Daily request review in day_sweep.py. Separate the source and answer lines (3),
# validate private message references and optional roles (25 net), select the
# two checks independently (2), require a resolution for a reviewed answer (3),
# compare references by task and field (7), flag a resolution without a
# reviewed answer (2), report the count (2) and identify an inline reply
# target by its channel and local record number (6).
PLUGIN_BUDGET += 3 + 25 + 2 + 3 + 7 + 2 + 2 + 6


# D5 repeated selected handoffs. integrate.py retains the parent (2 net),
# filters candidate inputs together (11), verifies the exact match separately
# (8 including spacing) and replaces the mixed-only search (-3 net).
CORE_BUDGET += 2 + 11 + 8 - 3
PLUGIN_BUDGET += 2 + 11 + 8 - 3


# D5/A77 carried project mail in project.py. Compare the Git tree to the
# original messages (11), gate the commit, push and readback (7), check
# claims and preserve existing files (15 net), mark only the verified
# repository's messages and report the result (6 net).
CORE_BUDGET += 11 + 7 + 15 + 6
PLUGIN_BUDGET += 11 + 7 + 15 + 6


# D5/R15 divergent landing in integrate.py. Inspect all staged paths (3),
# reject an incomplete read (2), identify owners and hold the move (4).
CORE_BUDGET += 3 + 2 + 4
PLUGIN_BUDGET += 3 + 2 + 4


# H1, workspace.py. Verify installed launchers and Git configuration (14),
# recognize the default data files and disabled examples (26), and use
# those files for new repositories with a second check before checkout (17).
PLUGIN_BUDGET += 14 + 26 + 17

# R3/R7/R8 one decision. Inert preparation, review and question checks (127),
# rejection and owner-only proposals (23), CLI (14), shared guard checks and
# read-only previews (41), startup and reply guidance (11), send scopes (8).
CORE_BUDGET += 127 + 23 + 14 + 41 + 11 + 8
PLUGIN_BUDGET += 127 + 23 + 14 + 41 + 11 + 8

# R5 daily requests. day_sweep.py extracts action text (7), shares a private
# JSON reader (4), checks the independent inventory (13), compares entries
# (4) and exposes the option, results and exit status (6).
PLUGIN_BUDGET += 7 + 4 + 13 + 4 + 6

# R5 meeting export checks. verify_transcripts.py recognizes filed headings
# and notes (5), reconstructs ordered, nonempty recorder sections (25),
# and excludes appendices before locating the primary passage (2).
PLUGIN_BUDGET += 5 + 25 + 2

# R1/R2/R4 held assignment. Record the exact reported hold (7), expose its
# blocked status and check it at turn end (3), then confirm a final reply
# or warning only when the hook is through requesting revisions (7).
CORE_BUDGET += 7 + 3 + 7
PLUGIN_BUDGET += 7 + 3 + 7

# R3 and R8. decisions.problem detects an improvised consent phrase (3),
# recognizes send/hold buttons (3) and explains the standard decision (2).
CORE_BUDGET += 3 + 3 + 2
PLUGIN_BUDGET += 3 + 3 + 2

# R5. verify_transcripts.py locates complete contained recordings (4),
# identifies failed sources (5), bounds gap samples (3) and shows both (4).
PLUGIN_BUDGET += 4 + 5 + 3 + 4

# R3 and R8. decisions.py recognizes direct reply instructions (1) and
# distinguishes what to type from a quoted example (12). Hook passes the
# original message to this check instead of stripping all quotes (-1).
CORE_BUDGET += 1 + 12 - 1
PLUGIN_BUDGET += 1 + 12 - 1

# R13.5. repo_state.py includes manual repositories (4), validates the
# active inventory (32), reads local refs and working copy state (28),
# compares private branch identifiers and missing tips (33), and adds
# read-only options, usage and a separate result code (12).
PLUGIN_BUDGET += 4 + 32 + 28 + 33 + 12

# R3 and R8. approvals.py serializes a whole refusal under the dispatch lock
# and reports each result (5). decisions.py checks every displayed code (1).
CORE_BUDGET += 5 + 1
PLUGIN_BUDGET += 5 + 1

# R3 and R8. decisions.py identifies the originating connector harness (4),
# checks its hook spelling (3) and stops an unverified Codex app preview (2).
CORE_BUDGET += 4 + 3 + 2
PLUGIN_BUDGET += 4 + 3 + 2


# R2, R3, R7, R8, R13.5. Verify the claim registry even on a failed listing
# or invalid claim list (12). Resolve the protected launcher's program, alias
# and prefixes (72). Enter the shared planner (30) and dispatch original
# workspace requests (13). Reconstruct native evidence and verify an idle
# owning thread, original folder, policy and next turn (148).
CORE_BUDGET += 12 + 72 + 30 + 13 + 148
PLUGIN_BUDGET += 12 + 72 + 30 + 13 + 148

# R3, R5, R8. Bind a provider draft to its checked and filed copies (87),
# store the single attempt with its restart and concurrency checks (99),
# reconcile the provider result (30), command line (24), shared verifier
# (8). Local Messages checks the draft without spending permission (26).
PLUGIN_BUDGET += 87 + 99 + 30 + 24 + 8 + 26

# R1, R2, R4, R5, R7, R8, R13. Compare browser identities and popup
# inventories (80), check claims and exact tips at sync (21), bind reviewed
# wording to the original assignment (35), verify a calendar replay (7).
# Check transcript storage (21), pilot launch (27) and options (11).
# The shared planner removes the second argument parser (10).
PLUGIN_BUDGET += 80 + 21 + 35 + 7 + 21 + 27 + 11 - 10

# R5. Verify every named speech section before the notes, including each
# section boundary and primary markers (29). Bind the ordered sections to
# the exact saved file, source digests and all source ranges (35).
# Check the reviewed introduction separately so it cannot hide speech (22).
PLUGIN_BUDGET += 29 + 35 + 22

# R1, R3, R5. Select the installed claims runtime for collection users (3).
# Refuse an incomplete reader (3) or Messages guard (3) before taking action.
PLUGIN_BUDGET += 3 + 3 + 3

# R3, R7. Check each launch path against earlier permission changes (25).
# Bind the executable to that decision (2), record direct, recursive and
# same-file targets and require one informed write decision (16).
CORE_BUDGET += 25 + 2 + 16
PLUGIN_BUDGET += 25 + 2 + 16

# R3, R8. Match the prior decision to the chat and exact action (5).
# Accept a delayed replacement only after both earlier windows end (4).
# Allow a new preview after verified expiry without spending the grant (5).
CORE_BUDGET += 5 + 4 + 5
PLUGIN_BUDGET += 5 + 4 + 5

# Overlapping recordings (1.10.0 of the transcripts skill). The verifier compares a line by its speaker
# label, time and words: 53 lines for the key, a turn's parts, a time on the line above, numbered speakers
# and naming what differs, and 60 for their patterns, constants and comments. Reviewed fields on a manifest
# row add 97 lines: reading them (18), their line pairs (8), which lines can be context (12), the saved
# passage (10), placing an export around them (31) and carrying them through each file (18). A second
# account takes 50: the share of wording in every stretch (18), the places under it (9), the lines to carry
# and the account too short to compare (14), and line spans (9). The joint check adds 57 to account for
# every line of every file and export. The proposal for a reviewer is 157, and its options and output 36.
PLUGIN_BUDGET += 53 + 60 + 97 + 50 + 57 + 157 + 36
# The named fetch adds 20 lines to check a registration without recording it and to keep reviewed sections.
# The daily review adds 16 to count plan entries without an ID and say whether a missing ID can be one.
PLUGIN_BUDGET += 20 + 16
# It adds 28 to report an entry under a heading it does not read apart from a missing request: which entries were
# read (2), where a wanted ID stands outside them (16), the note that says what to do (4), carrying the result (3)
# and printing it (3).
PLUGIN_BUDGET += 28
# The named fetch (1.11.0 of the transcripts skill). A shortcut is no document: 15 lines to tell the search's rows
# apart (9) and to keep no document, several, or more than one page of results open (6). A reviewed document ID
# takes 33: reading the saved headers for the document and its transcript tab (17), the option and its check (4),
# the branch that reads it with no search (8), and refusing a document that no longer holds the saved tab (4). An
# image address told apart from notes and speech takes 83: the address pattern, the digest that sets addresses
# aside and the count of changed ones (36), what a filing check accepts and records (30), a saved export beside
# the document (7), the window (5) and the fetch's own result (5). Its usage text is 6.
PLUGIN_BUDGET += 15 + 33 + 83 + 6
# Tabs a batch creates. Reading a batch's result by position takes 38 lines: the batch's name, the pattern of a
# step's own part and whether a batch holds a create step (8), the tabs a batch created (23), a call's input kept
# beside its name with each call answering as a tuple of numbers (5), and starting on such a batch and recording
# each tab (2).
CORE_BUDGET += 8 + 23 + 5 + 2
PLUGIN_BUDGET += 8 + 23 + 5 + 2
# Joins between recordings (1.12.0 of the transcripts skill). What a reviewer may set aside takes 49 lines: the
# cells of a table row and a time that introduces a source (12), a comparison row that quotes an export (16), a
# title that reads as a turn (17), and a link's pattern with the remainder texts (4). A turn held in part takes
# 56: how a source turn and a saved line share it (22), reading split_turns on a row (32) and its shape in a
# manifest (2). The joint check adds 129: which export carries each line and who speaks (10), a title's label
# and the exports' words (8), a comparison row among saved context (1), a split line covered by its parts (29),
# each export's words in its own order (16), the stretches it alone holds (9), the rule at a join (29), the
# places that differ (5), labels the file lacks (11), turns given to another speaker (5) and the counts in the
# result (6). Comparing words takes 71: letters and runs (10), agreement beside a join (15), the places two
# accounts differ with the lines that agree (34), and two speakers on one stretch (12). The proposal adds 61: a
# turn held in part (13), a title (7), the pairs that differ (2), both readings and which pairs stay open (12),
# the exports' words and the saved labels (2), the listed differences and speakers (21), counts and rows (3) and
# the note (1). Options and output are 21: --readings (5), the remainder (1), the printed differences, speakers
# and labels (13) and the counts (2).
PLUGIN_BUDGET += 49 + 56 + 129 + 71 + 61 + 21
# The daily review (3.32.0 of the rituals skill). A further heading read by name takes 65 lines. The plan's reader
# has 42 of them: a heading's words as a caller names them (5) and what a named heading says (1), what the nearest
# heading says apart from whether it holds entries (3), a named heading and a heading that is itself an entry (9),
# the bullets beneath such a heading as its detail (2), its entry closed at the next heading and at the plan's end
# (8), one place that makes an entry of a list row or of a heading (2), whether a block carries a Decay ID (5) and
# the reader's own account of all this (7). The comparison has 23: the names given and a name with no word in it
# (6), where each was read (3), the lines that say so (11), the option (2) and printing them (1). The count of
# entries with no ID on a passing comparison takes 10: one rule for the exit status, which the comparison now needs
# before it returns (5), carrying the count (2) and its sentence (3). A relative link compared by its file takes 33:
# the link pattern and the file a destination leads to (15), its import (1), the folder of each list and of a file
# named for an asked request (8), the rows matched that way (4), the option (3) and counting them in the output
# (2). The usage text is 2.
PLUGIN_BUDGET += 65 + 10 + 33 + 2
# 5.67.0. DeepSeek Harness 0.3.0 takes 18 lines of the core: the line's floor and the two events that move a chat's
# folder, with the refusal of a move that names no folder or crosses a sealed one (3 in dsh.py), and in the guard
# the tools a DeepSeek chat is known to offer, the rule that any other name waits for the code (14) and one more
# line of the note that says which names wait and why (1). The daily release check takes 218: the check, its cache,
# the session-start line, the choice of install line and the command (180 in update.py, one of them the onboarding
# line printed under the launcher's), the doctor's line (25), the subcommand (7), the hook's note (5) and its name
# among the checks the machine review does not run (1). The whole plugin has 4 more in setup, the note on an
# organization's text that names 4.x's command, and 53 in the root conftest for tests on a sandboxed runner: its
# description (6), the kernel's answer (7), need_sandbox (10), headless_shell_flags (7), the selection hook and its
# receipt (18) and the summary line (5).
CORE_BUDGET += 18 + 218
PLUGIN_BUDGET += 18 + 218 + 4 + 53
# 5.68.0. Closes and tabs read from the Chrome extension's own results add 145 lines to tab_use.py, and each
# ceiling rises by 144. The extension's words as its results hold them are 18: the note that says so (2), the
# patterns of a call's tab context, the tabs left, a close, an opened tab and the group a navigation calls for first
# (6), the answer that a group is gone (2), the mark of a navigation that reused a tab (1), the new-tab page and a
# group's number at any depth of quoting (2) and the three notices on a close (5). Seven new functions take 78, each
# with the two blank lines after it: a result's text parts (6), a group listing as JSON (11), the tab a navigation
# opened (22), the tab a close closed (7), the tabs a listing holds (14), the first tab of a group a listing made
# (11) and a chat's own reservation on a tab (7). Reading a batch's result gives back 1, since it now shares the
# text parts and the context pattern. The pass over the record takes 15: its account of what each kind of call
# shows (3), where each call was asked and answered with the group numbers its result is the first to hold (6) and
# each call read by its kind (6). Following the calls takes 35: the account of what confirms a close and when a
# listing is read as a creation (4), which calls are followed (6), the one statement that ends a wait (1), each
# waiting call settled by its kind (6), a close confirmed against the listings called after it (15), a close
# followed only on the tab the chat reserved (2) and the notice for a call with no usable id (1). One line comes off
# the raise: the ceilings stood two lines above the measured size from 5.60.0 and one since 5.65.0, and this raise
# leaves none.
CORE_BUDGET += 18 + 78 - 1 + 15 + 35 - 1
PLUGIN_BUDGET += 18 + 78 - 1 + 15 + 35 - 1
# 5.69.0. A DeepSeek chat asks with the guard's hold alone, a code that reaches it late expires with the way to a fresh
# one, and `synthesis approvals` never says nothing waits where it cannot read what does: 51 lines, and each ceiling
# rises by 51. approvals.py takes 29: the docstring line on a late code in dsh (1), a code spent unused there with its
# request gone (3), the way to a fresh code with the note that says why (3) and the expired code's note (3), each with
# the two blank lines after it (4), and the check of which approval folder or record this process cannot read (13,
# with its two blank lines 15). cli.py takes 10: `approvals prepare` refused in a dsh shell with the route it names
# (4), and the listing refused where the state cannot be read or the shell names no chat (6). decisions.py takes 7:
# the dsh guide with the note that says why (6) and the turn-end check choosing it in dsh (1). hook.py takes 5: the
# line a dsh hold adds (1) with its text (3), and the fresh-code route in the prompt hook's notes (1).
CORE_BUDGET += 29 + 10 + 7 + 5
PLUGIN_BUDGET += 29 + 10 + 7 + 5
# 1.13.0 of the transcripts skill: three shapes from a review of real filings that the checks refused, and each export's
# order: 52 lines, all in verify_transcripts.py. A time to the millisecond takes 1, the note on its pattern (the pattern
# changes in place), and the reason that names a saved turn giving the start of a range alone takes 1. A mark where the
# recording changes takes 35: its pattern and note (4), reading a split through a mark, with the blank lines around it
# (17), the remainder's text (1), the saved line as the joint check reads it (2), applying each mark, refusing one that
# another export also holds and counting them (8), and the remainder and the printed count in the output (3). A split
# that one export checks alone takes 9: whether the export's time is kept (1), every word and the time on the lines it
# lists (7) and the count in its result (2), less 1 where the saved lines an export carries replace the refusal they
# had (5 lines out, 4 in). Holding each export's lines to its own order takes 6.
PLUGIN_BUDGET += 1 + 1 + 4 + 17 + 1 + 2 + 8 + 3 + 1 + 7 + 2 - 1 + 6
# 1.13.0 of the transcripts skill, at commit time: a short whole meeting passes the gate on its filing record, and the
# records are checked as the git index holds them: 156 lines, all in fetch-meeting.py. The usage lines and the note on
# the two modes take 5, the subprocess import 1. The header reader shared by the saved headers and the index takes 6 (a
# function over text, 20 in, and the reader's loop that now calls it, 14 out), and the record parser shared with
# read_filing 4. The commit-time section takes 131, each part with the two blank lines after it: its heading and four
# patterns (9), git run with the environment it inherits (9), the index's regular files (11), their bytes from one
# cat-file (14), a record's checks (32), the staged files in a source-filings folder (20), the records that cover one
# meeting file (24) and the command's lines and exit (12). The options take 5 and running them before any config 4.
PLUGIN_BUDGET += 5 + 1 + 6 + 4 + 9 + 9 + 11 + 14 + 32 + 20 + 24 + 12 + 5 + 4

# The same release reads a table that pairs the exports' times, which the same review reported: 12 lines in
# verify_transcripts.py. Gathering the times an export gives takes 5 with the blank lines around it, the note on a row
# with no quotation 3, reading the cells that hold a time alone 2, and the two checks that pass the times in 2.
PLUGIN_BUDGET += 5 + 3 + 2 + 2
# 5.71.0. The review step answers in the hook's time, and refuses only a staged line that runs a review: 46 lines, all
# in guards.py, and each ceiling rises by 46. The Python reader's deadline, asked at each step that follows a value,
# takes 4: the check with its note (3) and the blank line after it (1); it is asked where a name's values are followed
# and where a part of one is (2), and the two passes that asked it inline give back 2 (each check 2 lines, now 1).
# Reading what a staged line runs takes 42: the pattern of the review's words and the programs that run none of the
# words they are handed (2), and _runs_review (36: its line and docstring 11, reading the line in each spelling the
# guard reads 6, an unreadable line or one that defines a function or alias 2, a command whose words are a review's 4,
# the words where the guard cannot follow what may run them 12, and the answer that none does 1), with the two blank
# lines before it and the two after (4). decisions.py's refusal asks it in the line that matched the text (0).
CORE_BUDGET += 4 + 2 - 2 + 2 + 36 + 4
PLUGIN_BUDGET += 4 + 2 - 2 + 2 + 36 + 4
# 5.72.0. A reader new to a message's context reads its opening: 77 lines, all in recipient_review.py, and the core's
# ceiling rises by 77; the plugin's rises by 79, with 2 in the root conftest.py. The re import takes 1, the new reader's
# questions with their note 5, and the paragraph pattern and the sixty-word opening 2. _opening takes 11: its line and
# docstring (3), a message of sixty words or fewer read whole (2), its paragraphs (1), a greeting line passed over (2)
# and the cut at the sixtieth word (1), with the two blank lines after it (2). _beyond takes 7: its line and docstring
# (2), the names taken out (2) and the words left (1), with two blank lines (2). Checking the sender's introduction
# takes 17: its note (2), the opening (1), the introduction where there is one (2) and its names (1), each answer's
# words in the opening (4, one of them requiring why now and why these readers, and what is introduced with how it
# helps as both or neither), each new name with its defining words (2), the refusal (2), the plain words beyond a
# product's name (2) and the introduction bound into the draft's fingerprint (1). known() takes 4 with the blank line
# after it, the view's refusal of a new reader with no introduction 2, passing over names in the quotation loop 2, and
# asking the new reader's check 2. _first_contact takes 24: its line and docstring (3), the names a reader lists (4),
# each defined at its first use in the sender's words (5), where the example starts (2), each opening answer before it
# in the sender's words (7, two of them for an answer left empty where nothing is introduced), the plain-words check
# (2) and the blank line after it (1). The fields read, the questions asked, the passages searched and the quotations
# that may be null change in place (0). conftest.py's fixture answers the new questions from its opening's first word:
# the re import (1), that word and the introduction (2), the reading built from the questions (4 lines where there were
# 6) and the readings keyed by each reader's own questions (3 where there were 2).
CORE_BUDGET += 1 + 5 + 2 + 11 + 7 + 17 + 4 + 2 + 2 + 2 + 24
PLUGIN_BUDGET += 1 + 5 + 2 + 11 + 7 + 17 + 4 + 2 + 2 + 2 + 24 + 1 + 2 - 2 + 1

# A91, the release after 5.71.0: a session holds one board wake at most, and a wake whose mail was read by the time it
# is delivered runs no turn: 56 lines, and each ceiling rises by 56. board.py takes 31: the session's `prompted` time
# (1); the wake's fixed text, moved from wait.py, and WAKE_GRACE (2); _wake, the record's path (2); claim_wake (11: its
# line and docstring 5, the lock 1, reading the record, the session and the time 1, the pending test and its answer 2,
# the new record and its answer 2); woken (7: its line and docstring 3, the text test and its answer 2, taking the
# record down 1, the answer 1); and the two blank lines before each of the four (8). _claim_lock takes the lock's name
# in place (0). hook.py takes 17: WOKEN with the two blank lines after it (3); user_prompt_submit's docstring (1); at a
# wake's delivery, taking its record down (1), the block with its test and return (4) and the turn's start recorded
# (2), the inbox read moved before the notes (0: 1 in, 1 out); the note for a wake whose turn runs (3); and stop's turn
# end, recorded in a `finally` only for a turn that ends (3: `reason` set before the try and in the fail-open branch,
# and the `finally`; its six lines moved, 6 out and 6 in). wait.py takes 8: the text moved out (-1), wake's docstring
# (2), the pending wake's claim, test and answer (3), and a failed queue kept as a value whose record is dropped (4:
# the failure read in the try 1, the success test and answer in place of the one return 1, the drop 1 and the
# failure's answer 1).
CORE_BUDGET += 31 + 17 + 8
PLUGIN_BUDGET += 31 + 17 + 8

# The call before the ask in a DeepSeek chat, and a shell its sandbox keeps out of the synthesis home (a live run of
# 2026-12-21): 49 lines, and each ceiling rises by 49. decisions.py takes 4: the dsh guide two lines longer, with the
# call first and the code left to the tool result (2), the note on why (1), and the send-back of a code no call
# returned carrying that guide in dsh (1). project.py takes 14: Unbound, the brief read and what the board still has,
# with its docstring and the two blank lines after it (10), the line of resume's docstring that names it (1), and the
# board's refused write raised as Unbound (3). cli.py takes 27: resume printing the brief and the one line, and exiting
# 1 (7); tabs telling a refused write of its record from any other error (3) and the line that says so (1); _refusal,
# naming the sandbox only where the kernel says this process is inside one and the refusal is the sandbox's, with its
# docstring and the two blank lines after it (15); and the import of errno (1). tab_use.py takes 4: record, the one
# name of the record's path, with the two blank lines after it.
CORE_BUDGET += 4 + 14 + 27 + 4
PLUGIN_BUDGET += 4 + 14 + 27 + 4

# 5.72.0. synthesis claims protection in DeepSeek Harness as far as the adapter's live run passed, and the doctor's `dsh`
# line and setup's install lines say whether that claim is in force: 16 more lines of the core and 18 of the whole
# plugin, and each ceiling rises by that. dsh.py takes 15: NOT_PROTECTED's 2 lines go (-2), RUN, the run that passed,
# takes 1, and protection 14 (its def 1, its docstring 3, the run it rests on 2, the reason it is not in force 5 and the
# sentence either way 3) with the 2 blank lines after it (16); the module's docstring says so in its own 3 lines.
# doctor.py takes 1: dsh_checks reads the `dsh` line's status and sentence from protection (1); its section comment, its
# docstring and what the line says is installed change in their lines. guards.py's hold on dsh's own command says what is
# true now in its own 5 lines. Beyond the core, setup.py takes 2: the verified repeat's line and the dry run's each print
# the sentence on a line of their own (2); the install's lines, the release it read handed to _finish_dsh_install, and
# the section's comment change in their lines.
CORE_BUDGET += -2 + 1 + 16 + 1
PLUGIN_BUDGET += -2 + 1 + 16 + 1 + 2
# 5.72.0, the claim held to its evidence: `dsh` is ok only where the live run's step 1 holds, on the run's system, with
# the adapter code the run was made on (held in CI by tests/test_doctor_dsh.py), and setup says no more than the doctor:
# 9 more lines of the core and 17 of the whole plugin, and each ceiling rises by that. dsh.py takes 8: RUN's adapter
# digest on a line of its own (1), SYSTEM, this system in RUN's words (1), and protection 6 (its docstring 1 more, the
# first of the doctor's two lines that is not ok 1, another system 1 and that line's reason 2 among the reasons, and
# the `ok` sentence's conditions 1 more). doctor.py takes 1: the `dsh plugin` and `dsh record` lines are read before the
# `dsh` line, which is given them (1); dsh_plugin and dsh_record lose their underscore, since setup calls them, and the
# docstring and the two lines that list them change in their lines. Beyond the core, setup.py takes 8: _dsh_claim, the
# sentence from the doctor's own two lines, 6 (its def 1, its docstring 2, its body 3) with the 2 blank lines before
# it; the verified repeat's, the dry run's and the install's lines call it, and the section's comment says so, in
# their lines.
CORE_BUDGET += 1 + 1 + 6 + 1
PLUGIN_BUDGET += 1 + 1 + 6 + 1 + 8
# 5.73.0. A publish of selected records lands its checkout, a checkout that holds only published copies moves by its
# branch alone, and a close says its commit is not published: 23 more lines of the core, and each ceiling rises by
# that. integrate.py takes 19: the module's docstring says how such a checkout moves in 1 more line and land's
# docstring in 1 more; in land, the two trees are read and compared in 2 lines under the 2 that say why (4), and the
# branch is moved by `update-ref` from the commit inspected (1); unpublished, what a close adds about its commit,
# takes 10 (its def 1, its docstring 2, the branch and its upstream 2, a branch without one 2, the upstream's name 1
# and the sentence 2) with the 2 blank lines before it (12). project.py takes 4: the comment that says why records
# land, the published line now kept for the landing's report in its own line, and 3 for a landing that fails after
# the publish, which is said under it (the try, the errors it answers and the line it gives). cli.py's close prints
# what unpublished adds in its own line, and worktree.py's docstring names the divergent move that needs a clean
# index in its own 3.
CORE_BUDGET += 1 + 1 + 4 + 1 + 12 + 1 + 3
PLUGIN_BUDGET += 1 + 1 + 4 + 1 + 12 + 1 + 3
# 5.73.0, the inbox read that asks before it shows (reported on 5.72.0 the evening it shipped: inside a harness's
# sandbox a read showed a message, failed at its read marker, and the retry showed it again): 25 more lines of the
# core, and each ceiling rises by that. board.py takes 17 for marking_refused, which asks whether the markers a read
# leaves can be written: the 2 blank lines before it, its def 1, its docstring 3, the folders it asks about 2 (the
# session's read markers, and the project's record of carried messages when the read has some to show), the try 1,
# the loop 1, the folder made 1, the probe named, written and removed 3, the refusal caught and returned 2, and None
# where nothing refused 1. cli.py's inbox takes 8: the unread messages listed in a line of their own before any is
# shown 1, the question 1, its `if` 1, the one line it prints in 4, and the exit 1. guards.py names the new writer in
# the line that lists the board's, with no line more.
CORE_BUDGET += 17 + 8
PLUGIN_BUDGET += 17 + 8

# 5.74.0, a records publish that carries the session's own index commits (2026-12-22: `synthesis index set` commits
# the shared project index alone and pushes nothing, a records publish took only the commits that touch the selected
# records, and so the first publish after an index commit went out from a clean copy of the upstream and left the
# shared checkout off it, every day at each project's day open): 14 more lines of the core, all in integrate.py, and
# each ceiling rises by that. REGISTRY, the index's path, 1. _rides, which says whether a commit changes the index
# alone, 5: the 2 blank lines before it, its def 1, its docstring 1 and its return 1. publish takes 5: the comment
# that says why 2, the session's own index commits named 1, and the `if` and the line that put them back among the
# commits to publish, in their order, 2. _integrate takes 3 for an index commit that no longer applies upstream: its
# `if` 1, the reset of the temporary worktree 1 and the continue 1, so the records still go and the landing names the
# commit that stayed. publish's docstring says so within its last line, with no line more.
CORE_BUDGET += 1 + 5 + 5 + 3
PLUGIN_BUDGET += 1 + 5 + 5 + 3

# 5.74.0 also, what waits for the person in other chats and what became of each ask (A93, 2026-12-22: someone working in
# several Claude Code and Codex chats at once missed asks they never saw; in five weeks of one person's records about
# one ask in five ran out of its 15 minutes, in half of those while they typed in another chat, and an expired request
# left no record at all, so that share had to be rebuilt from the chats' own records). No window and nothing that is
# held changes. 169 more lines of the core, and each ceiling rises by that. approvals.py takes 122. TOLD_REACH, how far
# a chat's record is read for the telling, and TO_PRINCIPAL, the Codex calls that put words before the person (a
# question card, a message to them), 4: their 2 lines and the 2 blank lines after them. _record_end, the position a
# request notes so that the read starts where its chat's record ended, 9: its def 1, its docstring 1, the try that
# sizes the record 5 and the 2 blank lines. _said, which lines of each harness's record are the agent speaking to the
# person, 19: its def 1, its docstring 3, the payload 1, Claude Code's assistant entry with its question card 5,
# Codex's question card 4 (the 2 lines that leave every other record out, the 2 that read the card), its assistant
# message 3 and the 2 blank lines. told, when the chat's record first shows the agent naming the code, 24: its def 1,
# its docstring 4, the request's position and chat with their check 3, the bounded read 6, the lines that name the code
# and are the agent's 8, and the 2 blank lines. waiting, the asks told and not answered in every chat but the caller's,
# 17: its def 1, its docstring 3, the loop over the pending requests with the ones it leaves out 7, the telling and the
# row 3, the sort 1 and the 2 blank lines. _outcome, one line for each settled request, 15: its def 1, its docstring 4,
# the request that carries nothing 2, the row and its write under a suppress, since a count never costs a decision, 6,
# and the 2 blank lines. stats, the lines `approvals stats` prints, 27: its def 1, its docstring 2, the rows of the
# span 6, who was asked, who ran out of time and how long an answer took 3, the first line 2, each outcome's count 2,
# the share and each kind's 5, the answer time 3, the return 1 and the 2 blank lines. _expire takes 3: the request read
# before it goes 2 and its outcome once it is gone 1. _withdraw_one takes 1 and _receive 3: the outcome of a withdrawal
# or a rejection, of a reply typed late (in two places) and of a grant. _file_request notes the position within its
# own two lines, with no line more. hook.py takes 22: _elsewhere_note, the one line a prompt carries while an ask waits
# in another chat, 16 (its def 1, its docstring 3, the import 1, the asks by chat without the caller's own threads 5,
# the blank line and the chat's name 3, the parts 1, the sentence 2), the 2 blank lines after it, and its call under a
# try 4, since what waits elsewhere never costs a prompt. cli.py takes 25: _asks, which prints the list or the counts,
# 19 (its def 1, its docstring 2, the import 1, the state it cannot read 4, the counts 3, the list 7, the return 1),
# the 2 blank lines after it, the 2 lines that send `waiting` and `stats` to it, and 2 in the parser: the second line
# of the help and --days.
CORE_BUDGET += 122 + 22 + 25
PLUGIN_BUDGET += 122 + 22 + 25

# 5.75.0, approvals someone who works in several chats at once can keep up with (A93, 2026-12-22: in five weeks of one
# person's records about one ask in five ran out of its 15 minutes). An ordinary ask waits a day; a browser or
# computer-use step, a send that names a clock time and a line that presses keys keep 15 minutes from the telling, and
# an approved action still starts within 15 minutes of the typing. What an approval binds is checked when it is spent,
# and an ask ends when that changes; past 15 minutes the exact stored call is handed back. What waits in other chats is
# said once for each change, one banner carries only a count, a chat can withdraw its own ask, and day close lists what
# waits. A message between the principal's own chats is reviewed with no code, and more plain reads are proven. Each
# change of an ask's state leaves a row, which `approvals stats` counts. 819 more lines of the core and 839 of the whole
# plugin, in the three blocks that follow, and each ceiling rises by that. approvals.py takes 283. TTL_SECONDS, the one
# window of 15 minutes, goes (-1). START_SECONDS, the 15 minutes from the typing to the action's start, which an ask
# tied to the moment waits too, 1. REPLY_SECONDS, the day an ordinary ask waits, 1. MOMENT, the kinds of ask tied to the
# moment, 2: its comment 1 and its line 1. STANDING, the kinds that are read and never spent, 1. FACTS, what a call's
# subject binds beside the call (files, commits, remote tips), 1. CALL_LIMIT, the most of a call's JSON a request keeps,
# 1. _tied, whether an ask is tied to the moment, by its kind or by the guard's mark, 5: its def 1, its docstring 1, its
# return 1 and the 2 blank lines after it. _ends, when an ask's time to answer ends, 12: its def 1, its docstring 2, the
# time of filing 1, an ask that names none 2, the day 2, the telling and the 15 minutes from it 2 and the 2 blank lines
# after it. _until, when the ask a decision answered ended, 6: its def 1, its docstring 1, the times the decision
# recorded 1, its return 1 and the 2 blank lines after it. _lapses, when a decision whose typing no record shows ends,
# 6: its def 1, its docstring 1, when the hook received it 1, its return 1 and the 2 blank lines after it.
# reply_deadline, whose check of the time reads _ends, gives back a line (-1): the check in 2 lines where there were 3.
# of_the_moment, the context the browser and computer-use checks run in, which marks what is filed inside and asks the
# mark of what is spent inside, 12: its decorator and def 2; its docstring 2; the mark read and set 2; the try, its
# yield and the mark put back 4; and the 2 blank lines after it. judging, the context that names the call being judged,
# for the request to keep, 13: its decorator and def 2; its docstring 3; the call read and set 2; the try, its yield and
# the call put back 4; and the 2 blank lines after it. _kept_call, the exact call a request keeps, or its SHA-256 and
# size where it is too long or types words, 13: its def 1, its docstring 3, the call 1, the cases that keep nothing 2,
# whether it types words 1, its bytes 1, what is kept 2 and the 2 blank lines after it. _call_text, a call as one JSON
# text, 4: its def 1, its return 1 and the 2 blank lines after it. request, which takes the mark of the moment, 5: its
# docstring, on the mark and on the facts 2; the facts its subject binds 1; and the mark, and the facts with the key of
# the call without them, in the entry 2. _file_request, which files the request, 6: what changed since an earlier ask of
# the call 1; a folder only its owner reads, since a request can hold a private message 3; the write, now of a record
# built first in the 2 lines that wrote it 1; and the row of the ask 1. _end_changed, which ends this chat's asks and
# unused approvals of the same call once what they bind has changed, 18: its def 1; its docstring 3; the new facts by
# the call's key 1; the loop over the records 1; the record read 1; another chat's or a shell's left alone 2; what moved
# 2; where something did, its file, its row and its note 4; its return 1; and the 2 blank lines after it. _moved, the
# words for what differs between two asks' facts, 14: its def 1; its docstring 1; the start 1; the loop over the kinds
# of fact and its two sides 2; the loop over the items that differ 1; the commits, the branch and what it is called 3;
# the sentence 2; its return, six at most 1; and the 2 blank lines after it. short, a checkout by its folder's name, 6:
# its def 1, its docstring 1, the split at a named branch 1, its return 1 and the 2 blank lines after it. since_then,
# the sentence a hold adds when its request replaced an ask, 6: its def 1, its docstring 1, the request's note 1, its
# return 1 and the 2 blank lines after it. _expire, which now gives each request its own end, 1: the times and folders
# in 1 line where there were 2 (-1); a spent code kept as long as any ask could wait, with its comment 3; the request
# read 1; the grace after an ask's end in 2 lines where there were 3 (-1); and the request no longer read here (-1).
# told, which first gives the telling the request keeps, 7: its docstring 2; the kept telling 2; where an earlier read
# ended 1; and how far this read reached, handed back 2. TOLD_STEP, how much more must be read before a request notes
# it, 3: its line 1 and the 2 blank lines after it. keep_tellings, which keeps with each waiting request when its chat
# told the principal, or how far the record was read, 22: its def 1, its docstring 4, the codes found told 1, the loop
# and its suppress 2, the request read 2, its telling 1, the code counted as told 1, nothing new to keep 2, the lock and
# the test that the request is unchanged 2, the write 1, the row of the telling 2, its return 1 and the 2 blank lines
# after it. _row, the one writer of outcomes.jsonl, a row for each change of an ask's state, 15: its def 1; its
# docstring 3; the suppress, since a count never costs a decision 1; the time asked and the kinds 2; a record that names
# neither 2; the row 2; the file opened and written 2; and the 2 blank lines after it. _outcome, which now hands its row
# to _row, gives back 4 lines (-4): the check of the record and the row it wrote (-8), the telling 1, the row of a
# telling no prompt had kept 2 and the row of the outcome 1. changed, the row of an ask that ended because what it binds
# changed, 7: its def 1, its docstring 2, the suppress 1, the row 1 and the 2 blank lines after it. _asks_since, each
# settled ask joined from its rows, 22: its def 1; its docstring 1; the asks 1; the file, its lines and a line that
# cannot be read 3; the row's fields 3; the ask it belongs to 2; its kinds and its telling 2; its filing 2; its use, or
# a use taken back 2; its end 2; its return 1; and the 2 blank lines after it. _spread, a median and a share within a
# bound, 6: its def 1, its docstring 1, the times sorted 1, its return 1 and the 2 blank lines after it. stats, which
# counts asks in place of rows and says how long an approved action took to start, 2: its docstring 2; the reading of
# the rows, now _asks_since's, in 1 line where there were 6 (-5); the approvals an action was due from, and their starts
# 3; each kind's line in 2 lines where there were 3 (-1); the answer time in 2 where there were 3 (-1); the time to
# start 2; and the approvals never used 2. age, how long ago, in minutes or hours, 6: its def 1, its docstring 1, the
# minutes 1, its return 1 and the 2 blank lines after it. withdraw_asks, which withdraws a chat's own asks and unused
# approvals, all of them or those of one action, 23: its def 1, its docstring 3, the lists it fills 1, the lock 1, the
# waiting requests that can still be answered 4, the approvals not yet used 4, the approvals joined to the asks 1, the
# loop that withdraws each that matches and says its kind and age 5, its return 1 and the 2 blank lines after it.
# _withdraw_one, which leaves a row for an approval withdrawn before its use, 2: the case and the row. _acknowledged,
# what the answer to a typed code says: the action's age and, past 15 minutes, the exact stored call, 18: its def 1; its
# docstring 2; the age 1; its words 1; an ask within its 15 minutes 2; the call kept 1; for a send, the live thread to
# read first 2; the call handed back 2; a call too large to keep, or that types words 3; its return 1; and the 2 blank
# lines after it. _receive, which takes the answer, 4: the mark of the moment in the decision 1, the facts and their key
# kept in the grant 1 and the stored call after what was granted 2. answered, the command's own check of its approval,
# 11: an approval typed whose 15 minutes to start are over, ended here so that the retry files a new ask, with the 2
# comment lines that say why 7; the row of the grant 2; the times and the call kept when the code's other requests stay
# 1; and the row of the use 1. put_back, which leaves a row when a use is taken back, 2: the test and the row. consume,
# which takes a step tied to the moment only on a grant whose ask was marked so, 4: the comment that says why 2, the
# test 1 and the row of the use 1. apply, which leaves the row of an effect the hook applied, 1: the row. PROPOSALS
# keeps its one line: the 2 blank lines that followed it now follow CALL_LIMIT. waiting, stage_send, staged_send,
# granted, _backing, outstanding and ready read the new windows in their own lines.
CORE_BUDGET += 283
PLUGIN_BUDGET += 283

# 5.75.0 also, where an ask is told, withdrawn and listed (A93): 156 more lines of the core and 176 of the whole plugin.
# banner.py, a new file, takes 105. Its docstring, which says what the banner never names and when it posts, 9: its text
# 8 and the blank line after it 1. Its imports, the json, sys and time modules, approvals and paths, 8: the annotations
# import 1, the three modules 3, synthesis's own 1 and its blank lines 3. WAITED, how long an ask stands told and
# unanswered before it counts, 1. EVERY, the seconds between two looks, 1. LAST, the last hour, when a chat is told once
# more, 1. SECONDS, the most a look may take of a hook, 3: its line 1 and the 2 blank lines after it. _Over, the
# exception that ends a look at its deadline, 4: its class line 1, its pass 1 and the 2 blank lines after it. _over, the
# signal's handler that raises it, 4: its def 1, the raise 1 and the 2 blank lines after it. _kept, which reads a small
# memory under a lock no hook waits for, and writes what the caller's judgment hands back, 23: its def 1; its docstring
# 2; the import of fcntl 1; the file opened 1; the lock, or the answer where another hook holds it 4; the memory read,
# empty where it is damaged 5; the judgment 1; the write 5; its return 1; and the 2 blank lines after it. _changed, how
# many asks have waited, when they are not the ones the last look found, 12: its def 1, its docstring 2, the judgment's
# def 1, the time now and of the last look 1, a look too soon 2, the asks that have waited 1, the judgment's return 1,
# the memory asked 1 and the 2 blank lines after it. news, whether a chat is to be told of what waits in others: for
# each change, and once more in an ask's last hour, 14: its def 1; its docstring 2; the judgment's def 1; the time 1;
# what it is told of now 1; the other chats' memory still live 1; the judgment's return 1; the memory asked, and told
# where it cannot be read or kept 4; and the 2 blank lines after it. look, which the hook runs as it ends, and which
# posts the banner where one is due, 25: its def 1; its docstring 3; another system or a hook already late 2; the
# pending asks, and none 3; the import of signal 1; the hook's own answer sent first 1; the handler 1; the try and its
# timer 2; the count and its test 2; the import of subprocess 1; the words, a count alone 1; the banner posted 2; an
# error that never costs the hook its answer 2; and the timer and the handler put back 3. board.py takes 1.
# AUTOPILOT_WAKE, how a run's scheduled prompt begins, so that the hook knows one from the principal's typing, 1. cli.py
# takes 4. cmd_approvals, whose lines name the withdrawal, 3: the refusal outside the hook in 2 lines where there was 1
# (1); and the line after a prepared action that says how to withdraw an ask, where the harness can 2. parser, which
# takes `withdraw` among the actions, 1: --all. _asks prints the day beside each time in its own lines. decisions.py
# takes 36. GUIDE, the words each chat is given on asking, 1: the withdrawal of an ask that no longer applies.
# _proposal, the action a chat prepared, read the same way for a review and a withdrawal, 23: its def 1; its docstring
# 1; the import 1; the chat and its harness 3; the staged record, its kind and its folder 3; the proposal and its tool
# 2; the tools it refuses 5; a shell line that runs a review 4; its return 1; and the 2 blank lines after it. review,
# which now reads the action through _proposal, gives back 11 lines (-11): the reading moved out (-17); the call to it
# and what it returns 2; and a call of a harness's own send tool, its text reviewed and no code asked 4. withdraw, which
# ends this chat's own asks of one prepared action, or all of them, and grants nothing, 23: its def 1; its docstring 2;
# the import 1; the chat and what cannot be read 1; a harness that cannot preview 2; the refusal where what waits cannot
# be read 2; the action's own digests, looked up as the guard would ask for it 7; the withdrawal 1; nothing found 3; its
# return 1; and the 2 blank lines after it. hook.py takes 10. _elsewhere_note, which speaks once for each change, 5: the
# question to banner.news and its answer 2; a blank line 1; and left, the time left in hours or minutes 2.
# user_prompt_submit, the prompt's hook, 3: the tellings kept before any answer counts 1; and the test that the prompt
# is the principal's own typing, not a wake or a helper's report 2. main, which ends each event with the banner's look,
# 2: the import and the call. Beyond the core, ritual_state.py takes 20. asks, what still waits for approval as the day
# closes, printed and never recorded, 18: its def 1; its docstring 3; the import 1; what waits read, with its try and an
# error said 6; the line where it cannot be read 2; the list 3; and the 2 blank lines after it. cmd_record, which prints
# it at day end, 2: the test and the print. autopilot_cli.py takes its wake's first words from board.py in the same
# line.
CORE_BUDGET += 105 + 1 + 4 + 36 + 10
PLUGIN_BUDGET += 105 + 1 + 4 + 36 + 10 + 20

# 5.75.0 also, what the guard binds, what it marks as tied to the moment, and what it no longer asks about (A93): 380
# more lines of the core, all in guards.py, and each ceiling rises by that. _judged_send, the check of a send, 1:
# whether its words name a clock time. _names_a_time, whether a message's own words, not a quoted header's, name one, 6:
# its def 1, its docstring 2, its return 1 and the 2 blank lines after it. check_deploy, which binds what is published,
# 2: the commits, tips and unread parts, read once 1; and a repository whose folder the shell fills in 1. _published,
# the commit of each checkout and named branch a push or deploy publishes, and the remote tip each follows, by local
# reads, 32: its def 1; its docstring 4; the lists it fills 1; the loop over the commands 1; the push and its checkout,
# or neither 5; the branches and tags it names 4; a push of what cannot be listed 2; the names kept by checkout 1; the
# loop over the checkouts and the current branch 2; each name's commit 4; the tip 4; its return 1; and the 2 blank lines
# after it. _tip, the remote-tracking branch the current branch follows, and its commit, 13: its def 1, its docstring 3,
# a detached HEAD 2, the upstream's name 1, one that has none or cannot be read 2, its commit 1, its return 1 and the 2
# blank lines after it. _commit, the commit a name is in a checkout, 6: its def 1, its docstring 1, git's answer 1, its
# return 1 and the 2 blank lines after it. _bound, the sentence that says what the approval binds to, 3: the remote tips
# named 1; and a move of one, and what could not be read, which keeps the ask to 15 minutes 2. check_pr_gate, which
# binds a direct push the same way, 4: the checkouts 1, what they publish 1, a checkout that cannot be read 1 and the
# folders on a line of their own 1. GIT_READS, the git subcommands that only read, 1: five more of them. EARLY_ANSWER
# and NOTHING, the switch a test turns off to read every program whole, and the answer that a program writes nothing, 1.
# OPENS_TO_WRITE, an open's mode that writes, 1. TREES, the calls that make a thing whose own write is a file, 1.
# _python_writes, which now answers early for a program that calls nothing that writes or starts anything, 43: each
# call's answer kept, with the blank line after it 2; asked, which reads that memory, and the def of reaches, which it
# held before 5; named_as, what a call is by its own words, shared by the early answer and the loop 12; trees and a
# blank line 2; quiet, a call that can neither write nor start anything 14; the early answer 2; the plain calls by
# identity 1; each function's calls to a parent's __init__, found once 4; the calls that make an object of each class,
# found once 3; a blank line 1; the objects of a class and its kin read from them 1; the naming that moved out of the
# loop to named_as (-8); the file a GIT_ variable has git trace to 2; a git read that _git_reads proves 1; and the mark
# that the program starts a command 1. DOCKER_READS, docker's subcommands that list or print, 1. GIT_GREP_RUNS, git
# grep's pager behind other letters, 1. GIT_LISTS, the git subcommands that list in one form and write in another, with
# the options of the listing form, 11: its comment 3 and its lines 8. SED_FLAGS, sed's options that take no value on
# either system, 1. SED_IN_PLACE, its in-place option, 3: its line 1 and the 2 blank lines after it. _sed_scripts, which
# refuses an option the two seds may read apart, 8: its docstring 2 and the words read in 15 lines where there were 9
# (6). _as_written, whether the shell hands a program its text as the line spells it, 10: its def 1, its docstring 4, a
# text the shell fills nothing in 2, its return 1 and the 2 blank lines after it. _spelled_as, whether each place the
# line holds a text is read as the end of one word, 13: its def 1; its docstring 1; the texts to read 1; the loop 1; the
# lexer, and a line it cannot read 4; the words that end so 1; the substitutions and heredocs inside 1; its return 1;
# and the 2 blank lines after it. _sed_writes, which reads a sed script whole, 2: a delimiter inside brackets that two
# seds read apart. _awk_reads, which proves an awk program only as the line spells it, 2: its docstring 1 and the option
# values the shell fills in 1. _git_reads, which proves git's listing forms, 19: its docstring 3; the one return that
# judged them (-2); an option that writes or runs 2; remote's reading forms 3; ls-remote's one 2; a subcommand with no
# listing form, or a word that may become an option 3; worktree's and stash's list 4; and the options given, and the
# return where all of them list 4. _docker_reads, which proves docker's listing commands over the local socket, 30: its
# def 1; its docstring 4; the import of hashlib 1; another subcommand, or a variable that moves docker 3; the program
# found and its configuration folder 2; a blank line 1; read, a configuration file or none 7; the configuration, refused
# where it names a plugin or the program is no compiled one 3; the context, and the default one 3; the endpoint of
# another 2; its return 1; and the 2 blank lines after it. _runs_on, whether Python goes on to run its input once its
# program ends, 14: its def 1; its docstring 2; the start 1; the loop over Python's own options 2; -i, or a word the
# shell fills in 2; the end of them 2; the step to the next 1; its return 1; and the 2 blank lines after it.
# _hides_a_module, whether the folder a module runs from holds a file Python would import in place of its own, 12: its
# def 1; its docstring 2; the folder 1; its files and those the line writes, or one that cannot be read 4; the names
# they would take 1; its return 1; and the 2 blank lines after it. _unread, which finds what a line runs that the guard
# has not read, 6: the Python modules that only print, in 7 lines where there were 3 (4); a sed script that the shell
# changes 1; and docker's reads 1. KEPT_FROM and KEPT_MOST, how long a text is looked up before it is read, and how many
# proofs are kept, 3: their line 1 and the 2 blank lines after them. _kept_proofs, the sealed file of them, 4: its def
# 1, its return 1 and the 2 blank lines after it. _proof_of, the hash a reading is kept under, of all it was made from,
# 12: its def 1, its docstring 3, the imports 3, synthesis's own files 1, the rest of what it rests on 1, its return 1
# and the 2 blank lines after it. _read_whole, which reads a long script once and keeps the answer that it writes
# nothing, 27: its def 1; its docstring 5; whether it is long 1; a kept answer whose paths still lead where they did 5;
# the call's own marks set aside 1; the reading, and the marks put back 5; the answer kept, the newest 500 of them 6;
# its return 1; and the 2 blank lines after it. _self_grant, the check of what a shell line runs, 3: whether Python runs
# on past its program 1, the hold's words for that 1, git's reads in 1 line where there were 2 (-1) and the file a git
# read's trace writes 2. check_desktop, marked of_the_moment, 1: the decorator. check_driven, marked the same, 1: the
# decorator. _sends, whether a call is a send, 2: a message to the principal's own chat, or to the chat's own thread,
# which is none. CHAT_MESSAGES, the tools that message another chat and the arguments each may be given, 6: the
# section's comment 4 and its lines 2. APP_MESSAGE, the desktop app's own such tool, 1. OWN_THREAD, the tools that
# attach to a chat's own thread, with their arguments, 3. HARNESS_SENDS, Claude Code's own tools that send, which its
# hook is not called for, 4: its comment 3 and its line 1. ANSWER, the words that answer an approval, 3: its line 1 and
# the 2 blank lines after it. _kept_chat, whether the prompt hook recorded a chat of this id on this machine, 8: its def
# 1, its docstring 2, the import 1, the chat's note 1, its return 1 and the 2 blank lines after it. _own_chat, whether a
# call messages one of the principal's own chats, 14: its def 1, its docstring 4, the app's tool 2, another tool or an
# argument not named 2, a Claude Code session 2, a Codex thread 1 and the 2 blank lines after it. _own_thread, whether a
# call attaches to its own chat's thread, 6: its def 1, its docstring 2, its return 1 and the 2 blank lines after it.
# _names_code, whether a text holds a pending code, 5: its def 1, its docstring 1, its return 1 and the 2 blank lines
# after it. check_chat_message, the review of a message to one of those chats, 5: its def 1, its docstring 1, its return
# 1 and the 2 blank lines after it. review_chat_text, the review itself, which refuses a code or words that answer one,
# 12: its def 1, its docstring 2, the import 1, the text 1, approvals that cannot be read 2, the refusal 3 and the 2
# blank lines after it. check_outgoing, the check of a shell line that sends, 1: whether it presses keys or names a
# time. guarded, whether a tool is checked at all, 1: Claude Code's own sends. _types, whether a tool types words, which
# no record keeps, 5: its def 1, its docstring 1, its return 1 and the 2 blank lines after it. check, which adds what
# changed to a hold, its deadline last, 6: the answer read for its code in 7 lines where it was returned in 1. The 4
# comment lines counted with CHAT_MESSAGES stand below _file_refs, and the 4 above PLISTS, which stood below _git_reads,
# now stand below _docker_reads: neither pair of functions takes them. Changed in their own lines, with none more: _void
# and _released, _shows (it calls _read_whole), _CALL, GIT_RUNS, SYNTHESIS_WRITES, check_self_grant, _review_reference
# and _check (a withdrawal beside a review) and _connector (the review of a chat's message).
CORE_BUDGET += 380
PLUGIN_BUDGET += 380

# 5.76.0 LinkedIn replies join the reviewed batch, and the release tool lets a pull request's own passing run stand for
# its merge's while that one has not ended (A96, A95). CORE, 27 more. sends.py, 24: CONVERSATIONS 2 (LinkedIn's row 1,
# its note 1); _BOX, which finds the box and its composer for the reading and for the cursor's script, 2, and the note
# on LinkedIn's form 4; _READ 4 (the words that name a removal 1, the box's words read by paragraph 3); COMPOSER_FOCUS,
# the script that puts the cursor in the box, 6 (its note 2); an entry's refusal 1 and the batch's request 1, which name
# LinkedIn; _reviewable 4, which refuses a browser entry in a harness with no browser_batch. guards.py, 3: the docstrings of _read_only_scripts 1 and _send_step 1, and the step's check, which lets the
# cursor's script through, 1. PLUGIN, 131 more: those 27, and 104 of the release tool.
# release.py, 104: the header's sentence on the rule 2; BASES,
# the bound, 1, and BASE_MOVES, the question put to GitHub, 5 (its comment 2, its 3 lines); _gh, one read of GitHub
# tried again after a server error, 10 (its def 1, its docstring 1, the loop 5, its return 1 and the 2 blank lines after
# it); ci_state 3 (24 lines where it was 21: its loop is _gh's, and it asks pull_request_run, refuses with its reason
# or prints the run it went by); pull_request_run, what GitHub must show, 53 (its def 1, its docstring 7, its read 2,
# the pull request GitHub names 8, its base never moved 8, the files 3, the branch's pull requests 6, the head's runs
# 5, the pull request's own 3, their jobs 6, its return 2 and the 2 blank lines after it); other_files, what the fresh
# clone must show, 30 (its def 1, its docstring 5, the clone made 4 and removed 3, its read of git 3, the merge and its
# files 5, the commits main has 3, the merge into each 3, its return 1 and the 2 blank lines after it).
CORE_BUDGET += 24 + 3
PLUGIN_BUDGET += 24 + 3 + 104

# And every page script within what the browser tool hands back (A96, seen live on 2026-12-23: it cut a report returned
# as one string at 1,000 characters). CORE, 3 more: sends.py, the note on why each script returns an object. PLUGIN, 127
# more: those 3, 40, 46 and 38. messenger_messages.py, 40: the docstring 2; WITHHELD 1; the extractor 18 (hundreds 1, a
# row's lines 5, the page's lines 3, a row's text read once 1, the room left in one read 6, the rows and those left out
# 2); loaded 7 (its docstring 1, the parts joined and a cut read refused 6); entry 5 (a name kept back 3, whose words
# were kept back 2); parse 6 (--end refused with rows left out 2, the line's words on withheld and left-out rows 2 and on
# a read that holds no more 2); a row's mark 1. chat_page.py, 46: the docstring 3; the extractor 17 (hundreds and pieces
# 2, the labels in pieces 2, the page's lines 3, the first message read and the room left 10); WITHHELD 1 and its count's
# words 1; loaded 17 (its docstring 1, the tabs after the value 6, a cut read refused 4, the pieces joined 6); read_chat
# 5 (a withheld message 3, each read's end 2); the coverage line 2. conftest.py, 38: browser_tool_prints, what that tool
# prints for a script's result, for the three test files that hand one on (its docstring 6, its 2 blank lines).
CORE_BUDGET += 3
PLUGIN_BUDGET += 3 + 40 + 46 + 38

# 5.76.1 An empty archive reads as empty, and a service's check may name the home folder (A96, seen live on 2026-12-23).
# PLUGIN, 4 more. messenger_messages.py, 2: parse takes the grid's one row for the page's own words on an empty list (5
# lines where it was 3). relied_on.py, 2: its docstring 1, the home put in for a leading ~ 1.
PLUGIN_BUDGET += 2 + 2

# 5.77.0 A run of the release commit that failed only because GitHub gave some of its jobs no machine counts as one that
# has not ended (A95, seen live on 2026-12-23). PLUGIN, 18 more, all release.py: ci_state 4 (its docstring 1, the jobs no
# machine took 1, the reason it prints 1, the refusal that says to run them again 1); listed_jobs, every job of a run or
# none, 8 (its def 1, its docstring 1, its read 1, its checks 2, its return 1 and the 2 blank lines after it), which
# takes 3 out of pull_request_run; unserved_jobs 8 (its def 1, its docstring 3, its read 1, its count 1 and the 2 blank
# lines after it); no_runner 1, which reads the machine's name too.
PLUGIN_BUDGET += 4 + 8 - 3 + 8 + 1
# The count of an autopilot run asks when the backlog stands still, and counts released work beside the open items
# (the principal's request of 2026-12-19). CORE, 12 more, all autopilot.py: FIRST_USE, the mark of released work and its
# date, 1; tally 8 (its docstring 3, the released item and whether the run has one it could work on 2, the days since the
# principal's last answer 2, the rule 1); stop_line's reason 3. PLUGIN, those and 1 more in autopilot_cli.py: the words
# beside the day's count.
CORE_BUDGET += 12
PLUGIN_BUDGET += 13
# Words the guard took for filename patterns, read as the shell reads them (A98, counted on 2026-12-23: 425 of them held
# lines in two weeks on one Mac). CORE, 53 more. guards.py, 14: _lex 2 (one redirect to several files stays untold); _put
# 8 (its docstring 1, a value built from another variable 5, the part of it no reading can tell 2); _variable_readings 4
# (a value made from the variable's own earlier one). shell_patterns.py, 39: EXPANSION 4 (its reason 1, itself 1 and the
# 2 blank lines after it); _brace_words 23 (its def 1, its docstring 3, finding a brace 5, its list 6, what cannot be
# told 2, a list's words 3, braces that are text 1 and the 2 blank lines after it); scan 8 (its docstring 1, an expansion
# taken whole 5, a class's own braces 1, the words made 1); Component 4 (an exclusion within one).
CORE_BUDGET += 14 + 39
PLUGIN_BUDGET += 14 + 39

# 5.77.0 A shell line with loops is judged on one reading of each fact (A98; 2026-12-23: two lines that only read were
# held, since the guard read the whole board 54 and 60 times and did not answer within 4 seconds). CORE, 30 more. guards.py,
# 27: _once, which keeps what a judged call has read, 14 (its def 1, its docstring 4, a read outside a judged call 2, one
# kept 4, a blank line before it and 2 after it); _lex, which splits each text once, 7 (its docstring 2, its body 2, the
# def of _tokens, which does the splitting as _lex did, 1 and the 2 blank lines before it); _pattern_files, the files a
# command word written as a pattern names, 10 (its def 1, its docstring 1, the 6 lines that stood in _look_alike and the 2
# blank lines after it), less the 5 lines _look_alike no longer has; and check_claimed's docstring 1. board.py, 3: the
# docstring of holders 2, and the path split once for every claim 1. Changed in their own lines, with none more: _entry,
# _tokens (its own call for arithmetic), check_claimed, _self_grant and check_hook_writes.
CORE_BUDGET += 27 + 3
PLUGIN_BUDGET += 27 + 3

# And a commit of many files reads the board once for their claims (A98). CORE, 1 more: commit_check.py, that one reading.
CORE_BUDGET += 1
PLUGIN_BUDGET += 1

# And a program handed a link into a harness's records is answered, by where the link leads (A98; it never was, since a loop
# in the guard could not end). CORE, 3 more, all guards.py: _self_grant 1, the protected paths left once a file is let go
# of, which ends the loop where none is; _python_writes 2, the places a loosely taken word names and the links among them.
CORE_BUDGET += 3
PLUGIN_BUDGET += 3

# 5.77.0 A Slack post and the file it shares take one code (A70; 2026-12-21: four of them took two each). CORE, 243 more.
# sends.py, 190: KINDS 1; the reason, the connector's two calls, the slot's pattern and what a hold says of the one-code
# way 9; _bound, which binds the file an entry names, 12; _changed, whether it is still as it was bound, 9, asked as a batch
# is reviewed 1; _file_problem, why an entry is no such post, 13 (an empty file 2), and its place in _entry_problem 1; two
# files to one conversation 1; how to send one, said with the listing, 4; the file in the listing 1; _placed, an entry as
# its call must be, 4; _mark, one note in a batch's state, 7; _slot 3; _can_go, whether an
# entry is unsent and its code was typed here, 3; _taken, whether a slot was used for another entry, 5;
# hand_over, the hook's answer to the upload's line, 24 (its def 1, its docstring 3, the entry it names 8, the slot 7, the
# file 3, the note 2); _put, the post of the bytes, 23 (its docstring 2, no redirect followed 4, what each failure says 8,
# the rest 9); upload 28 (its docstring 2, the note taken once and its slot kept for its entry 13, the bytes read and
# compared 6, what it prints 3, the rest 4); unplaced, what a call still needs before it goes, 17 (its docstring 2); and
# the 24 blank lines after them. guards.py, 44: slot_address, the connector's own answer in the session's record, 18 (its
# docstring 3) and 2 blank lines; _file_step 3 and check_file_step 6 with 4 blank lines; in _judged_send the entry of such
# a call 2 and the call made before its upload 3; what the hold of the bytes by curl says 1; a line judged as the program
# its call names as the shell would run it 4, and none of the three lines that leave a sandbox with no code when that
# program is one the user can write 1. cli.py, 9: `sends upload` 7, its option's words 2.
CORE_BUDGET += 190 + 44 + 9
PLUGIN_BUDGET += 190 + 44 + 9

# 5.77.0 Three false holds of an agent's own test runs (A93; 2026-12-24: some 85 codes in ten days). CORE, 37 more, all in
# guards.py. A property is no file's name, 15: the languages that have properties 1, the pattern of one 1, _no_members 5
# (its docstring 3) with 4 blank lines, and in _spells the reading made a function, so a name found is looked for again
# without the properties, 4. A module folder that a program's own function hands back is that folder, 17: `passed`, the
# argument such a call gives back, 11 and a blank line, its place in `value` 3, and two lines of _path_values' docstring.
# A variable a JavaScript program only compares, or PATH handed on to the server a test starts, gives no address, 5: the
# pattern 1 with 2 blank lines, and two lines of _js_sources' docstring.
CORE_BUDGET += 15 + 17 + 5
PLUGIN_BUDGET += 15 + 17 + 5

# 5.77.0 A pull request in a repository of the principal's own waited when Codex's GitHub app opened it (A93; 2026-12-24: 33
# codes in ten days), and a mail or chat send that named such a repository among its arguments did not wait. CORE, 6 more,
# in sends.py: tool_repo's docstring 3, the repository's whole name 1, one name for all that are given and only for GitHub's
# tools 1, and its form 1.
CORE_BUDGET += 6
PLUGIN_BUDGET += 6

# 5.77.0 A message between the principal's own chats waited when it named this Mac as Codex's app does, `local`, and had no way
# to name another Mac of theirs (A93; 2026-12-24: 9 and 80 of 99 such codes in ten days). CORE, 5 more, in guards.py's
# _own_chat: its docstring 1, the host and the thread 1, this Mac's chats 1, the settings' other machines 1, and the note
# above the tables 1.
CORE_BUDGET += 5
PLUGIN_BUDGET += 5

# 5.77.0 The same after an independent reading (A93; 2026-12-24): a protected file's name on a list, under a line that ends in
# a bracket, was let go as a property, and any tool with GitHub in its name counted as GitHub's. CORE, 8 more. In guards.py 1:
# a property is told from a file's name where a statement's parts are found, 5 fewer (_no_members with its pattern 8 and
# _spells 4 out; _joined 5, the pattern 1 and _self_grant 1 in), what a function hands back is read once, 5, and
# _own_chat's import 1. In sends.py 7: GitHub's tools 1, `listed` 3 with 2 blank lines, and tool_repo's docstring 1.
CORE_BUDGET += 1 + 7
PLUGIN_BUDGET += 1 + 7

# 5.77.1 A line that writes a shell script and runs it had the Python beside it read as that script's shell, and waited over a
# bracket or a quote (2026-12-24; 16 of 56 real lines that were held; with the next two causes, 48 of them pass). CORE, 15 more,
# in guards.py: _line_script 13, the texts a line feeds its programs as one script in which a Python text stays Python; and its
# 2 blank lines. _self_grant reads it where it joined the texts, and so does check_outgoing, for keys, clicks and mail.
CORE_BUDGET += 15
PLUGIN_BUDGET += 15

# 5.77.1 A folder with more than 256 folders in it was not moved, removed or copied onto without a code (22 of the 56). CORE, 51
# more, in guards.py: _stands_for 19, such a folder judged by itself, but for one at the top of the account or of its Library
# (Documents, iCloud Drive), which waits as before; _hooks_under 21, what in it git runs, and what leads out of
# it; their 4 blank lines; the names looked at 1; the claims in it 1, in check_claimed; and _hook_path 5 with 2 blank lines, less
# the 2 _hook_folder gives up, the hooks folder a repository's settings name.
CORE_BUDGET += 19 + 21 + 4 + 1 + 1 + 5
PLUGIN_BUDGET += 19 + 21 + 4 + 1 + 1 + 5

# 5.77.1 plutil on a path a variable starts was held as a change of folder (6 of the 56), and zsh's loop over the lines a
# command printed, `for f in ${(f)x}`, as a pattern of file names (4). A word that holds a NUL, as in `read -d $'\0'`, ended
# the check in an error. CORE, 10 more: what is literal in a word, in plist_options.py's outputs 1; in paths.real 5, a NUL that
# ends a word dropped and one inside a word still an error; and in guards.py 4, such a loop's head (LINES 1) read in _resolved
# as one over the value itself, 3.
CORE_BUDGET += 1 + 5 + 4
PLUGIN_BUDGET += 1 + 5 + 4

# 5.77.1 The day's offer of a newer release went to the day's first session start, and about nine in ten of those are threads an
# app starts for itself (1,028 of 1,155 in one week on one Mac), so the chat a person opened was told to make none (2026-12-24;
# A88 reopened by its first real use). A prompt the person types carries it, and it counts once the reply names the release.
# CORE, 32 more. update.py 17: notice's 29 lines go; look 8, the check a session start begins; offer 16, what the prompt carries;
# told 8, an offer no reply made given back; _on 6, the switch both read; their 6 blank lines; and 1 each in the module's and
# cache's docstrings. hook.py 15: _sits_here 7, whether a person is at the chat, and its 2 blank lines; the offer among
# user_prompt_submit's notes 3; and in stop 3, each reply of a turn that is to make the offer told to update.
CORE_BUDGET += 17 + 15
PLUGIN_BUDGET += 17 + 15

# 5.78.0 Inside a harness's sandbox a session could not write most of its own records (2026-12-24: sync marks, an unattended
# run, the ritual history, holds, teardown notes and the audio check's busy times were each refused there, and the commands
# run again outside it). CORE, 40 more. paths.py 13, the one list of those places: its two names 5, places 4, their 4 blank
# lines. sandbox.py 16, what both harnesses' rules and setup read from it: make_places 12 with its 2 blank lines, a comment 1,
# and the snapshots' stores among what is sealed 1. audio.py 4, the busy times written in the file itself, since a sandbox lets
# a shell write that file and no other beside it. doctor.py 7, a place Codex may not write named: check_codex_board 6 and
# run_checks 1. setup.py 38, a release granting the places it adds and changing nothing else: codex_places 17, _codex_config
# 15, less the 11 configure_codex gives up to it, _places_made 5, their 6 blank lines, main 3, stage_sandbox 2 and _seal 1.
CORE_BUDGET += 13 + 16 + 4 + 7
PLUGIN_BUDGET += 13 + 16 + 4 + 7 + 38

# 5.78.0 A sandboxed shell can put a link in the place of any folder or file it may write, and what runs outside the sandbox,
# the hook, a commit and the person's own commands, wrote, marked and deleted wherever it led: the approval records, a harness's
# settings (2026-12-24, a review). CORE, 144 more. paths.py 125, the one way by which all that is written there goes: _folder 19
# and _into 11, each folder opened by its own name in the one above and never through a link; within 10, a file's folder held
# open so; _no_link 7, the refusal with its whole path; write_bytes 18, less the 10 write_json gives up to it; append 15, 6 of
# them for macOS, which tells one of two that make a file at once that it is not there; touch 4, remove 8 and remove_tree 15; links 7, what stands there named; their 20 blank lines and an import 1. hook.py 17: in
# session_start 11, the board's record kept where it can be and a link told to the person, in _upgrade_note 3 and
# user_prompt_submit 3 an event answered though a mark of its own is refused, an import 1, less 1 in _carried_since. doctor.py
# 9, check_links 7 with its 2 blank lines, and the machine review's run of it 1. board.py 5: touched 9 with 2 blank lines, inbox 4, a
# file that is no message passed over, woken 1, less 11 in touch, _claim_lock and the marks. checkout.py 3: _look 10 and
# _journals 4, git reading what no shell writes, less 11 in _journal, _open_log, _store and _own. install.py 2, the approved
# lines of an older release taken over by an install alone. cli.py 1 fewer: main 5, a refusal said on one line, and
# cmd_inbox 1, less 7 in _refusal and cmd_tabs. approvals.py 14 fewer: _drop 5 with 2 blank lines and void 1, less 22 in
# stage_send and put_back. integrate.py 1 and project.py 2 fewer. The scripts 44: sync_watermark.py 23 (_folder 10, _opened 8,
# save 2, 4 blank lines, less 1 in held), holds_state.py 15, autopilot_cli.py 3, ritual_state.py 3, teardown.py 1, less 1 in
# lapse.py.
CORE_BUDGET += 125 + 17 + 9 + 1 + 5 + 3 + 2 - 1 - 14 - 1 - 2
PLUGIN_BUDGET += 125 + 17 + 9 + 1 + 5 + 3 + 2 - 1 - 14 - 1 - 2 + 44

# 5.78.0 A database in such a place is worse than a file: SQLite 3.45.1 deletes whatever file a journal planted beside one names, as
# soon as the database is opened to be written (measured 2026-12-24). CORE, 22 more: tables.py 77, the same tables kept as JSON
# and worked on in memory (opened 24, _alone 16, _older 5, found 3, _names 2, and 27 of its docstring, imports, names and blank
# lines), less the 28 in assignments.py and the 27 in tab_use.py that opened a database each.
CORE_BUDGET += 77 - 28 - 27
PLUGIN_BUDGET += 77 - 28 - 27

# 5.78.0 What the principal typed could not be listed inside a sandbox, which keeps the archive sealed (about 100 refusals in
# two weeks on one Mac). CORE, 20 more: sessions.py 23 (_gained 41, from export_file's 37 and peek's 7; typed 13; _uncopied 4;
# prompts 3; 6 blank lines), and cli.py 3 fewer, the listing's steps moved into `typed`.
CORE_BUDGET += 23 - 3
PLUGIN_BUDGET += 23 - 3

# 5.78.0 A sandbox runs no process lister, so no tab could be registered there with its browser's lifetime. CORE, 25 more, in
# tab_use.py: _launched 11, the system asked for one process by its number; browser_instance 10, Chrome's own lock naming that
# process; the 2 modules it needs, and 2 blank lines.
CORE_BUDGET += 25
PLUGIN_BUDGET += 25

# 5.78.0 Both schedules logged in /tmp, where a sandboxed shell can put a link that launchd follows with the account's full
# access. CORE, 25 more: install.job_logs 8 and doctor.check_job_logs 9, a log there named, with 4 blank lines; and in review.py
# 4, the machine review running that check 2 and its step 2. setup.py 10: _job_log 7 with its 2 blank lines, register_day_end 1.
CORE_BUDGET += 25
PLUGIN_BUDGET += 25 + 10

# 5.78.0 Codex shows a plugin's symbol from the plugin's own folder, so each collection carries the one its listing names.
# build_collections.py 4: the images read with the licenses 1 and its docstring 1, and a named image that is not there refused 2.
PLUGIN_BUDGET += 4

# 5.79.0 Two checks asked for codes that ordinary work does not need (December 2026): a preview in Codex, for a field Codex never hands
# its hook (64 of the 209 codes one person typed in two days), and a plain commit where the repository's own hook runs a script of the
# release (318 of one repository's recorded lines of December). CORE, 178 more: decisions.py 12 (_handed 9 with its 2 blank lines, review
# 1); guards.py 166 (_hook_lines 26, such a hook judged by the lines it holds where the guard reads all that it runs; _only_git 84, a
# script of the repository's that uses only what is named: what it is 5, its state 4, how often a name stands 3, git's list 3, how a
# word of git's begins 7, what may be taken of a module 9, the files read each by itself 7, what each imported name stands for 6, every
# name, attribute and class pattern 14, a helper's words written out where it is called 14, each word git is given 7, the answer 5;
# _inert 14, a command that changes none of what a hook runs and runs no other, which is all that the hook, its Python apart, and the
# git command's line may hold; check_git_programs 6, which reads that line, and says so where the commit on a line of its own may need
# no code; _plainly 8, the shell's `read` of names of the line's own; _git_programs 2, a hook read in the work tree core.worktree names;
# _walk 1, the words of `[[ ]]`; what those go by 16: the modules and what may be used of each 7, what leads from one to another 3, what
# runs text 1, the keywords git may be started with 1, and four more patterns and lists; READER_WRITES 1, sort's options however they
# are spelled; and 8 blank lines).
CORE_BUDGET += 12 + 166
PLUGIN_BUDGET += 12 + 166

# 5.79.0 A scheduled mail purge ran from a copy that any session could change, with the mail password at hand. CORE, 44 more:
# sandbox.py 40, the seal check reading each file launchd opens for a schedule or hands it (_launch_paths 26 with 2 blank lines,
# _commands 10, loose_commands 2); guards.py 2, its installer among the scripts that change what runs unattended, and the two of
# its words that only read; review.py 2, that installer named as what mends the schedule. The scripts 666: the purge 225 (scan 29,
# every reply of the server checked whole before a message counts; main 44; the rules 30 and the config's lists 8; what a sender really
# wrote 29: text 3, decoded 17, each run of encoded words read by itself, addresses 6, plain 3, one form of each letter and blank;
# move_to_trash 12; folder_argument 7, a name in IMAP's own letters; what a preview prints 9; checked 5, its error 2; 50 of docstring,
# imports, one pattern and blank lines); its installer 427 (what the schedule may rest on 71: locations 20, readable_policy 23,
# definition 28; what launchd says it loaded 57: verify_registration 48, registered 7, _launchctl 2; install 63 with stage_plist 11,
# action 4, and the step back to the schedule
# before it 32; unload 15, which waits while launchd ends a run; usable 5 with _program 2, the job's own reading of the config before
# it is scheduled; name_others 14, an older schedule of the same purge; check 14, uninstall 17, main 34, home_environment 13; its
# error and valid 4; 71 of docstring, imports, names and blank lines); and _lib.py 14, a server's answer other than OK an error, and
# a connection that selects no folder itself.
CORE_BUDGET += 40 + 2 + 2
PLUGIN_BUDGET += 40 + 2 + 2 + 225 + 427 + 14

# 5.80.0 In the sandbox's pilot a chat could wake no Codex chat (2026-12-25): Codex lies inside its app, on no PATH, and a sandboxed
# shell cannot write in Codex's folder. CORE, 81 more: hook.py 25, each wake left on the board started from outside the sandbox
# (_asked_wakes: its signature and docstring 4, the folder read through no link and up to a limit 6, a hook that runs in a sandbox
# leaves them 3, each started and its sender told where it cannot be 8, 2 blank lines), its call 1, and the event's own answer out
# before it 1; cli.py 26, `synthesis wake` for mail sent without one (cmd_wake 14 with the sender told of a refusal 2, 2 blank lines,
# its options 4), which the hook runs too, and a message said to be delivered though its wake was not left (cmd_msg 6); wait.py 19,
# the sender told (unwoken 3 with its 2 blank lines) and wake 14 (left for a hook from inside a sandbox 4, or where no call tells of
# one 3; the command found as the doctor finds it 1; the sender told of one a hook could not start 2; its docstring 3 and imports 1);
# board.py 5, the mark a wake is left as (ask_wake 3 with its 2 blank lines); update.py 4, what a hook starts takes no program from
# the session's own PATH (the PATH 1, its use 1, why 2); paths.py 1, a folder no one has made yet costs a hook call no module; and
# sandbox.py 1, why the Console's settings are sealed too.
CORE_BUDGET += 25 + 26 + 19 + 5 + 4 + 1 + 1
PLUGIN_BUDGET += 25 + 26 + 19 + 5 + 4 + 1 + 1

# 5.81.0 In the sandbox's pilot `gh` failed on every call and no program could list processes (2026-12-25), so each would have
# waited for a code outside the sandbox. CORE, 12 more: sandbox.py 9, what Claude Code's managed settings open (OPEN 2), why each
# is open, what that costs and what stays shut 6, and the docstring that names it 1; and guards.py 3, the hold of a command
# outside that sandbox names the list of what works inside it.
CORE_BUDGET += 9 + 3
PLUGIN_BUDGET += 9 + 3

# 5.81.2 In an app's sandbox the health check called a firewall off that was on (2026-12-26): macOS's own tool says so there, whatever
# is set. CORE, 11 more, all in doctor.py: _unseen 7 with its 2 blank lines, how a line ends that a sandbox may hide, which the lines
# on Muse's approval, Codex's catalog, FileVault and the firewall share; and check_security 4: that ending asked for once 1, what a
# sandbox hides told apart from what is off 1 and said without a step to fix it 2. The repository's conftest 10 (no test reads the
# two files an administrator installs on a Mac: one that runs the CI jobs got them, and seven of the doctor's tests read them).
CORE_BUDGET += 7 + 4
PLUGIN_BUDGET += 7 + 4 + 10
# 5.82.0 A project is held to its finish line, and nobody is asked about a retry (2026-12-26): projects had run for days and weeks on
# work they gave themselves and shipped nothing, and the count that was to stop such a run rested on labels the run wrote itself.
# CORE, 542 more. finish.py, new, 522: its docstring, imports and constants 44 (the question that ends a stop and its three answers 2, the
# test before each piece of work 2, what marks a step, a wait, a first use and an answer already given 5, the days and the words kept 3);
# the reading of a finish line 108 (_date 10, day 6, Line 28, _steps 4, read 18, entries 15, of 11, of_run 8 and _contributes 9, less the
# one line they share); what this Mac saw of it 60 (_file 8, _change 16, look 36: the open steps' new low, what shipped, the question put);
# what a chat is told 86 (sentence 21, form 7, missing 8, stopped 13, grown 9, brief 17, _mine 11); the principal's answer 39 (typed 16: the
# words typed in the project's own chats; _plain 4, accept 19: no step, later date or lifted stop without them); the turn's end 45 (turn_end
# 31, shown 14: the line they see once a day); an unattended run 38 (refusal 9, held 10, idle 19: a wake that finds nothing to do starts no
# turn); what shipped, read from public addresses by the command alone 54 (places 13, _published 25, refresh 16); the command 52 (_one 28,
# command 24); less 4 of rounding between these groups' blank lines. autopilot.py 128 fewer: the count by labels is gone (tally 50, _held
# 26, stop_line 17, _answered 14, _label 8, _asked 7, brief 7, turn_end_reason 2, Plan 2, its eleven constants 11 and one more in the
# docstring), and two come (ALL_WAIT 7 and owned 7: every open step waits on someone). wait.py 83: `wait checks`, which starts again by
# itself what GitHub had no machine for (checks 49, _gh 12, main 16, its two patterns 4, the usage 2). reply_check.py 25: a reply that
# asks about a retry (three patterns 13, asks_retry 7, check 5). integrate.py 16: a landing that would change a file a guard reads where it
# stands (guarded_file 12, land 4). cli.py 11 (`synthesis finish`: cmd_finish 5, its words 6). hook.py 9 (stop 5, user_prompt_submit 4).
# guards.py 2 (the new writers' names 1, one delivery takes one code 1). decisions.py 1 (the same, in the guide) and project.py 1 (the
# finish line first). PLUGIN, those less 30 in autopilot_cli.py: cmd_cycle 31 and two constants of the count, less three lines that name
# the stop. The repository's conftest 13: the job that runs only the sandbox tests loads the files that name need_sandbox and no
# others, since loading every test took it to its limit on GitHub's Intel Mac (the_sandbox_job_loads 8 with its 2 blank lines, and
# its import 1), and a run that would leave out a test which that job does not load stops and names it 4.
CORE_BUDGET += 522 - 128 + 83 + 25 + 16 + 11 + 9 + 2 + 1 + 1
PLUGIN_BUDGET += 522 - 128 + 83 + 25 + 16 + 11 + 9 + 2 + 1 + 1 - 30 + 13

# 5.83.0 The chats on a person's Macs see and message each other (2026-12-27): what one had to tell the other he had carried by hand, once
# in nine screenshots. CORE, 853 more. macs.py, new, 688: its docstring, imports and constants 44; the setting and which Mac this is 16
# (_at 3, setting 8, machine 5); the reading of what another Mac wrote, where nothing is taken on trust 44 (_fits 2, Newer 2, _word 3, _said
# 3, _when 2, _object 10, _listed 11, _message 11); what is known of the others 25 (others 11, ago 3, _awake 3, unlooked 4, here 4); where an
# address goes 52 (_named 3, _choices 4, route 41, elsewhere 4: this Mac first, one other, never a guess); a message left for the look 37
# (_workspace 6, send 31: seven refusals, the repository of its own workspace, and what will become of it); what a chat is shown 28
# (on_the_way 7, rows 12, arrived 9); one repository in one look 60 (_Through: git 12, _keep 5, _made 4, read 9, of 3, content 4, push 9); the
# look 239 (_public 8, _repositories 4, _each 6, look 16, _look 41, _learn 21, _tell 19, _take 23, _deliver 26, _brought 3, _queued 16,
# _hand_on 13, _publish 33, _sent 10); turning it on and off 49 (_asked 5, join 27, _withdraw 6, leave 11); and 94 of blank lines and the
# lines that name its parts. wait.py 62: an idle Claude Code chat's watcher (idle 26, _idle 3, _rewoken 13), a sender on another Mac
# (sent_by 6, main 3, watching 1), a wake through that watcher (wake 4), and 6 blank lines. doctor.py 27: check_macs 24, its 2 blank lines
# and its call. board.py 22: a message under the id it was sent by (_post 1), one refusal of a broadcast for both ways (once 8, message 6
# fewer), who wrote from another Mac and how to answer (message_heading 7, author 4), an address that names nothing here (NobodyHere 2),
# and 6 blank lines. hook.py 19: the watcher's event (idle 11 with its 2 blank lines, main 2, the docstring 1) and what became of a
# message, said at the next prompt (user_prompt_submit 3). cli.py 17: `synthesis carry` 4 with its 2 blank lines, who 3, msg 4, wake 2, their
# words 2. sessions.py 12: a git that asks nothing and what it said, for both that run one (unattended 7, git_said 5, _brief 3, _fetch_one
# 12 fewer, their constant and blank lines 9). codex.py 3, review.py 2 and guards.py 1: the watcher is no hook of Codex's, who mends the
# line, and the new writers' names. PLUGIN, those and 92 in setup.py: `setup.py macs` (register_macs 46, unregister_macs 13, _kept_in 5,
# _carry_plist 2, main 6), a schedule handed to launchd once its last run is over, for all three (_load 12, the two others 8 fewer), and
# 16 of the section's name, its label, the usage line and blank lines.
CORE_BUDGET += 688 + 62 + 27 + 22 + 19 + 17 + 12 + 3 + 2 + 1
PLUGIN_BUDGET += 688 + 62 + 27 + 22 + 19 + 17 + 12 + 3 + 2 + 1 + 92

# 5.84.0 A chat that goes in circles is sent back to ship, and the principal is asked only for what is theirs to decide (2026-12-28):
# chats worked for days and closed no step, and most of what they were held for needed no one's answer. CORE, 447 more. finish.py 130:
# the hours since a step closed (_timed 19, _hours 2, look 5, _entry 3), the words that send a chat back and once for each stretch
# (astray 12, _crossed 12, BACK 1), a turn that is still running (_next 8, running 15, _harmless 9), the open steps at each prompt
# (prompted 26, where typed 12 is gone), turn_end 7, sentence and shown 4, and 19 of constants, docstring and blank lines. guards.py 86:
# what the guard cannot read runs or goes back to the chat, and is never the principal's (Unread 12, _unread_answer 24, REWRITE 4,
# _sealed_roots and _runtime 7, _as_held 3, check_self_grant and _self_grant 11, _unmatched 13, _unread 3, five names 5); plain readers
# known as such (three patterns 3); one reading kept for a call (_read_script 9); what a push or a pipeline reaches (_line_pushes 13,
# _text_pushes 34, _pipelines 13, check_deploy 9, less 33 of check_pr_gate, _published and _targets); a browser or desktop step by what
# others see of it (_repl_reach 16, SHARED 2, DOCUMENT_SITES 2, TITLED 3, REPL_REACH 1, _pages 2, check_desktop 4, UNNAMED_OSA 1,
# _quiet_calendar_write 2, _posted_bodies 2, check_outgoing 6, less 2 of _acts_outside); a local tool by its names (_tools_spelled 15,
# LOCAL_SENDERS 6, four patterns 5, _mcp_calls 5, _check_mcp 7); a folder of the principal's own that goes whole (_whole_folder 9);
# _hooks_under and _landing 2; 31 of blank lines and comments; less 163, since a repository's own hook is read as any other line
# (_only_git 84, _hook_lines 26, _inert 14, check_git_programs 14, _unread_line 12, seven constants 13). sends.py 77: a test or build run of a pipeline is no post to colleagues (pipeline_run 43,
# _api_call 17, its patterns 9, command_send 2, 6 blank lines). decisions.py 72: a question that only asks leave goes back once
# (asks_leave 11, _once 11, leave 10, _said 10 less 8 of reply_problem, reply_leave 3, its patterns 16, the guide 2, the review 1, card
# 1, 15 of comments and blank lines). commit_check.py 53: tests that outgrow the product (outgrown 21, _weighed 14, its constants 6, problems 5, 7
# blank lines). hook.py 19 (_astray 14, stop 2, pre_tool_use 1, 2 blank lines), paths.py 6 (turn_moment 4, 2 blank lines) and
# reply_check.py 4 (check). Two of these lines fit under the ceiling as it stood.
CORE_BUDGET += 130 + 86 + 77 + 72 + 53 + 19 + 6 + 4 - 2
PLUGIN_BUDGET += 130 + 86 + 77 + 72 + 53 + 19 + 6 + 4 - 2
# Its review found ways past the principal that these had opened, closed here. guards.py 114: a folder that holds other chats' work
# copies (_holds_work 24, _emptied 10, check_destructive 4, _landing 2, PICKS_OUT 1); a key that sends on a page no program named
# (_repl_reach 4, its six patterns 7, check_desktop 6); a save that moves money, access or what the public is served (GRAVE 5,
# ACCOUNT_SITES 3, _for_others 3, SETTINGS_PAGE 1); a push to a branch a site is served from (_live_push 7, LIVE_BRANCH 1); a program's own
# copy, an archive or git over a harness's settings (_self_grant 4, _shows 1, STARTS_HELD 1); a queue that names its tool (DATA_NAME 2,
# _tools_spelled 2, FROM_DATA 1); someone else's calendar (_quiet_calendar_write 3); a folder named like the synthesis home (HOME_NAMED 1);
# an AppleScript that only reads or draws (1); 20 of blank lines and comments. sends.py 15: a pipeline by its name, tag and values
# (_reaches 11, LIVE 1, CHECKS 1, 2 blank lines). commit_check.py 4: a fix with its test beside what other chats added (outgrown). finish.py 3
# and hook.py 1: a question left open is no work. decisions.py 1: a question goes back once. Three of these lines fit in the core as it stood.
CORE_BUDGET += 114 + 15 + 4 + 3 + 1 + 1 - 3
PLUGIN_BUDGET += 114 + 15 + 4 + 3 + 1 + 1

# 5.85.0 A command that leaves Claude Code's sandbox asks nobody, and mail reaches a chat that was quiet for long (2026-12-30): with a
# code for each, a day's ordinary work in the sandbox would have asked the principal all day. CORE, 121 more. guards.py 86: what leaves
# (check_leaving 25, _no_way_inside 11, _synthesis_runs 6, _ran_inside 10, LEAVES and KEPT_OUT 2), what needs a code runs outside, on that
# one (_held_inside 8, _asks_outside 5, _one_code 6, _check 3), 12 blank lines and a comment, less 3 of check_unsandboxed. sandbox.py 17:
# the programs with no way inside 11 (where ASK 1 is gone) and what a chat is told of them at its start (leaving_note 6, 2 blank lines, one
# line fewer above them). board.py 6 (awake), wait.py 7 (watched 5, 2 blank lines), hook.py 3 (session_start) and approvals.py 2 (consume).
CORE_BUDGET += 86 + 17 + 6 + 7 + 3 + 2
PLUGIN_BUDGET += 86 + 17 + 6 + 7 + 3 + 2

# 5.86.0 A message about work its reader can't use yet goes back to the chat that wrote it (2026-12-31). CORE, 21 more, all in
# recipient_review.py: the words of the question (USABLE 4 and a comment), the four kinds that go first (FIRST 1 and a comment of 2), the
# draft's reason for going first, held to its own words (7), and what the chat is told to do (6). PLUGIN, 1 more: the tests' conftest.py.
CORE_BUDGET += 21
PLUGIN_BUDGET += 21 + 1

# 5.86.0 A POST that only looks something up at a web service needs no code (2026-12-31). CORE, 34 more. sends.py, 33: what an address is
# asked against, the table and the setting (_looks_up 16 with its words, and 2 where a web call asks it), the test for a calendar's address
# on its own (3), an address with no scheme and the words that hold a key, both told by _web_parts (7), the names of those options, the
# table's place and what the shell fills in (4), and a key left out of the message (1). guards.py, 1: such a word is no address. PLUGIN, 117
# more: build_lookups.py, which makes the table from what Google publishes.
CORE_BUDGET += 33 + 1
PLUGIN_BUDGET += 34 + 117

# 5.86.1 Chance letters in encoded data are no key, and a key inside it is one (2027-01-01: seven files refused in a day, with no way to
# approve them). CORE, 36 more. commit_check.py, 31: what a long run of base64 holds (decoded 12, ENCODED and CHECKSUM 2, their comment 6, 4
# blank lines), the patterns in their own case, which the archive's mask reads too (key_patterns 4, 2 blank lines), a private key found
# encoded (2), its import and a line of the docstring (2), less 3 of scan. sessions.py, 5: a run that holds a credential is masked whole.
CORE_BUDGET += 31 + 5
PLUGIN_BUDGET += 31 + 5

# 5.86.1 A large repository's files go out while the Mac is busy (2027-01-01): the clean checkout a handoff publishes from was made with
# every file of the repository, which took git longer than the two minutes it is given, so nothing went out when two small files were to go.
# CORE, 49 more. integrate.py, 47: what the repository's own programs read there (_reads 18: every file, or those READS names); the checkout
# that holds only that and what goes out (_without_files 14); which of the two is made (_integrate 3, one of them its docstring's); a landing's
# check that asks git about the paths it writes, not about every file (_blocking 5); READS, ASKED, an import and 4 blank lines (7).
# worktree.py, 2: the time a copy of every file gets, there and for a new worktree (COPY_SECONDS and a blank line).
CORE_BUDGET += 47 + 2
PLUGIN_BUDGET += 47 + 2

# 5.87.0 OpenCode and Google Antigravity get what the other four harnesses get (2027-01-01, the principal's request). CORE, 1,274 more.
# antigravity.py, 691: each of its four events in Claude Code's shape and the answer back (45, a docstring of 42 that says what each tool is
# to the guard, and 49 of names and words), a call by the names the guard reads (101), a step in a browser or in another app (130), its
# undocumented transcript read for a prompt, a compaction, a reply and what a command was typed (138), its folders and a helper that runs
# without the hook (51), and its settings files and versions (135, with a name for our entry that no repository can know, and the entry that
# stops every hook). opencode.py, 211, the same for OpenCode, whose events come whole. jsonc.py, 132: one entry put into and taken out of a
# person's settings file, with every other byte as it was. guards.py, 82: each command's subcommands and what they change (53), its
# settings' places and sessions (19), what a browser's page is there (2), typed input (2), and no code shown where none counts (2). hook.py,
# 45: the harness's module on both sides of an event, and a brief that comes with a prompt. doctor.py, 44: each one's version, plugin and
# hooks. paths.py, 43: their folders, programs and session ids. approvals.py, 15: the harnesses where no code counts, each with its reason.
# sends.py, 8: the repository a `gh` command names. install.py, 2, and wait.py, 1. PLUGIN, 153 more: folders.py, which installs into both
# (136), setup.py (14) and release.py (3).
CORE_BUDGET += 691 + 211 + 132 + 82 + 45 + 44 + 43 + 15 + 8 + 2 + 1
PLUGIN_BUDGET += 1274 + 136 + 14 + 3


def test_core_stays_within_its_budget():
    assert _lines((ROOT / "synthesis").glob("*.py")) <= CORE_BUDGET


def test_whole_plugin_stays_within_its_budget():
    code = [p for p in ROOT.rglob("*.py") if "tests" not in p.parts and not p.name.startswith("test_")]
    assert _lines(code) <= PLUGIN_BUDGET


# What the modules a pre-tool-use call for a shell command loads import as they load, by the module that asks.
HOOK_NEEDS = ("json", "os", "re", "signal", "sys", "time",                        # hook.py (signal: its deadline)
              "__future__", "_thread", "datetime", "fnmatch", "itertools", "math", "shlex",  # guards.py (_thread: loaded at start)
              "hashlib", "pathlib", "unicodedata",                                # approvals.py and paths.py
              "base64", "contextlib", "dataclasses",                              # board.py
              "urllib.parse")                                                     # sends.py


def test_shell_hook_modules_compile_no_patterns_as_they_load():
    """A normal call uses few of the guard's regular expressions, and compiling every one of them as the module loaded
    was most of its load (the coordinator, 2026-11-16: the hook's normal call over 50 ms; 125 compiles took 9.4 ms of a
    12 ms load, and `ls -la && git status` uses 18 of them). Each is compiled the first time a call uses it, and answers
    as the compiled pattern does."""
    import re
    import subprocess
    import sys
    probe = ("import re, sys\n"
             "sys.path.insert(0, sys.argv[1])\n"
             "made, real = [], re._compile\n"
             "def counted(*a, **k):\n"
             "    made.append(sys._getframe(2).f_code.co_filename)\n"  # what called re.compile, re.search and the rest
             "    return real(*a, **k)\n"
             "re._compile = counted\n"
             "from synthesis import approvals, guards, sends\n"
             "owners = ('/synthesis/guards.py', '/synthesis/approvals.py', '/synthesis/sends.py', '/synthesis/patterns.py', '/synthesis/shell_patterns.py')\n"
             "print(sum(f.endswith(owners) for f in made))\n")
    done = subprocess.run([sys.executable, "-I", "-S", "-c", probe, str(ROOT)], capture_output=True, text=True, timeout=120)
    assert (done.returncode, done.stdout.strip()) == (0, "0"), done.stdout + done.stderr
    from synthesis.patterns import LazyPattern
    lazy, real = LazyPattern(r"(?P<a>a)(b)?", re.I), re.compile(r"(?P<a>a)(b)?", re.I)
    assert lazy.pattern == real.pattern and "search" not in vars(lazy)  # nothing compiled before its first use
    assert lazy.search("xAb").groups() == real.search("xAb").groups() and lazy.match("ab")[0] == "ab" and lazy.fullmatch("A")
    assert [m.span() for m in lazy.finditer("aAb")] == [m.span() for m in real.finditer("aAb")] and lazy.findall("ab a") == real.findall("ab a")
    assert lazy.sub("-", "xaby") == "x-y" and lazy.subn("-", "aa") == ("--", 2) and lazy.split("xay") == real.split("xay")
    assert (lazy.flags, lazy.groups, lazy.groupindex) == (real.flags, real.groups, real.groupindex)
    assert vars(lazy)["search"].__self__.pattern == real.pattern  # from then on the compiled pattern's own methods answer


def _installed_pre_tool_call(runtime):
    """The Python arguments the installed launcher actually uses for this event."""
    import shlex

    launcher = runtime.parent / "bin" / "synthesis-hook"
    command, = (line for line in launcher.read_text().splitlines() if line.startswith("exec "))
    words = shlex.split(command)
    isolated = words.index("-I")
    assert words[isolated + 1] == "-S" and words[-1] == "$@"
    return [*words[isolated + 2:-1], "pre-tool-use"]


def test_the_installed_hook_imports_its_compiled_module(compiled_runtime, tmp_path):
    import subprocess
    from synthesis import install

    # Python reports an import of the module when it can use the installer's checked bytecode.
    # A directly executed source script is compiled again by the interpreter at every invocation.
    python = install.pinned(compiled_runtime.parent)
    assert python and install._compiled(compiled_runtime / "synthesis")
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "pwd"}})
    actual = subprocess.run([str(compiled_runtime.parent / "bin" / "synthesis-hook"), "pre-tool-use"],
                            input=payload, cwd=tmp_path, capture_output=True, text=True, check=True)
    measured = subprocess.run([python, "-I", "-S", "-B", "-X", "importtime", *_installed_pre_tool_call(compiled_runtime)],
                              input=payload, cwd=tmp_path, capture_output=True, text=True, check=True)
    assert measured.stdout == actual.stdout
    modules = {line.rsplit("|", 1)[-1].strip() for line in measured.stderr.splitlines() if line.startswith("import time:")}
    assert "synthesis.hook" in modules


def test_bash_guard_hook_is_fast(compiled_runtime, tmp_path, hook_budget):
    """What a session pays on every shell command: a new process that runs the installed runtime, compiled as the
    installer leaves it. On the principal's Mac the modules named above load in 27 ms, so twice that is 54 ms,
    beside the 50 ms the doctor's self-test holds there. The hook took 1.3 times when this was written (35 ms), and
    2.7 times with its own code compiled on every call (73 ms: the fault 5.8.1 fixed, which a fixed 150 ms had let
    pass)."""
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls -la && git status"}})
    hook_budget(_installed_pre_tool_call(compiled_runtime), HOOK_NEEDS,
                input=payload, cwd=str(tmp_path))


FILE_HOOK_NEEDS = tuple(name for name in HOOK_NEEDS if name != "urllib.parse")  # no send to read


def test_file_write_guard_hook_is_fast(compiled_runtime, tmp_path, hook_budget):
    """What a session pays on every file write (22.20): the guard reads where the file really leads and whether it is the
    guard's own settings or a git hook, beside the protected folders and the board's claims, within the same budget."""
    payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(tmp_path / "notes.md"), "content": "x\n"}})
    hook_budget(_installed_pre_tool_call(compiled_runtime), FILE_HOOK_NEEDS,
                input=payload, cwd=str(tmp_path))


def test_mcp_file_write_guard_hook_is_fast(compiled_runtime, tmp_path, hook_budget):
    """H7: what a session pays on every edit an MCP editor makes (Serena's, a filesystem server's): the guard judges its
    path arguments as it judges a file tool's, beside the connector rules every MCP call meets, within the same budget."""
    payload = json.dumps({"tool_name": "mcp__serena__replace_content", "cwd": str(tmp_path),
                          "tool_input": {"relative_path": "notes.md", "needle": "a", "repl": "b", "mode": "literal"}})
    hook_budget(_installed_pre_tool_call(compiled_runtime), HOOK_NEEDS,
                input=payload, cwd=str(tmp_path))


def test_the_hook_budget_fails_an_unnamed_import_a_name_nothing_imports_and_a_slow_call(compiled_runtime, tmp_path, hook_budget):
    """The budget is a test's only word on a hook's cost, so each way it can refuse is shown to refuse."""
    hook = _installed_pre_tool_call(compiled_runtime)
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}})
    with pytest.raises(AssertionError, match=r"synthesis\.sends imports urllib\.parse while the call runs: every call pays for it"):
        hook_budget(hook, tuple(name for name in HOOK_NEEDS if name != "urllib.parse"), input=payload, cwd=str(tmp_path))
    with pytest.raises(AssertionError, match="asyncio is named as a need and nothing of the call's own imports it"):
        hook_budget(hook, HOOK_NEEDS + ("asyncio",), input=payload, cwd=str(tmp_path))
    inside = "import time\n\ndef later():\n    import shlex\n\nlater()"  # inside a function, and the function runs
    with pytest.raises(AssertionError, match="the caller imports shlex while the call runs"):
        hook_budget(["-c", inside], ("time",))
    slow = "import time\nif not time:\n    import asyncio\ntime.sleep(0.25)"  # an import that never runs is no need
    with pytest.raises(AssertionError, match=r"the call took \d+ ms; its standard-library modules alone load in \d+ ms here"):
        hook_budget(["-c", slow], ("time",), rounds=3)


def test_a_call_that_met_a_busy_machine_is_timed_again_before_it_is_called_slow(tmp_path, hook_budget):
    """2026-11-13: on a shared runner whose whole job ran at half its usual speed, the guard hook's fastest of fifteen
    runs read 92 ms beside 45 for its modules, and the release waited on a hook that had not changed. Other work on
    a machine stretches the longer run more, so one block of rounds can leave the call without a single quiet run.
    A call over its allowance is timed for more rounds, all of them counted, before it is called slow; one that is
    slow in every round still fails (the test above)."""
    runs = tmp_path / "runs"
    runs.mkdir()
    busy = ("import os, time\n"
            f"n = len(os.listdir({str(runs)!r}))\n"
            f"os.mkdir(os.path.join({str(runs)!r}, str(n)))\n"  # a folder for each run: opening a file loads a module more on 3.9
            "time.sleep(0.3 if n <= 3 else 0)")  # the first look at it and its first three rounds meet a busy machine
    hook_budget(["-c", busy], ("os", "time"), rounds=3)
    assert len(list(runs.iterdir())) == 7  # one look, three rounds over, three more that settle it


def test_the_hook_budget_fails_a_runtime_that_is_not_compiled(compiled_runtime, tmp_path, hook_budget, monkeypatch):
    """What 5.8.1 fixed is what the budget has to catch, on any machine: it looks at the runtime, since by time alone
    an uncompiled one passed where starting a process costs more than compiling does. A process that may write
    bytecode compiles the runtime at its first call, which is how CI runs the suite; a session's hooks are told to
    write none, so the budget's own runs are told the same and leave the runtime as they found it (both found by a
    review before 5.8.1 was released)."""
    import subprocess
    import sys
    from synthesis import install
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)  # as CI runs the suite
    # Where the interpreter the launchers pin, run isolated as they run it, looks for compiled code: beside the source
    # and for its own version, whatever folder this process keeps compiled code in (Apple's Python keeps it under a
    # prefix, and the pinned interpreter need not be the one running the tests).
    python = install.pinned(compiled_runtime.parent) or sys.executable
    sources = [str(source) for source in (compiled_runtime / "synthesis").glob("*.py")]
    asked = subprocess.run([python, "-I", "-S", "-c", "import importlib.util as u, sys; print('\\n'.join(map(u.cache_from_source, "
                            "sys.argv[1:])))", *sources], env={}, capture_output=True, text=True, check=True)
    compiled = [Path(line) for line in asked.stdout.splitlines()]
    for file in compiled:
        file.unlink()
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls -la && git status"}})
    with pytest.raises(AssertionError, match="the runtime is not compiled for this interpreter, so every call compiles it"):
        hook_budget(_installed_pre_tool_call(compiled_runtime), HOOK_NEEDS,
                    input=payload, cwd=str(tmp_path))
    assert not [file for file in compiled if file.exists()]  # and the budget's own run of the call wrote none
