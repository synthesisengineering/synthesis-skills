# The harvester

`scripts/voice_harvest.py` rebuilds the principal's responses to agent drafts as decision points. It reads only,
unless `--write` is given, and calls no model.

Contents: Sources · The decision point · Responses · Chains and his words · Routing to deletion units · Third
parties' words · Codex code-mode scripts · Gmail · The counts · Writing · Known limits.

## Sources

| Source | Where it is read | What it gives |
|---|---|---|
| Guarded sessions | The session archive (`synthesis sessions export` keeps each harness's transcripts there in one form), main sessions only; Codex's own rollout for the calls a code-mode script made, which the archive does not keep | Each version the send guard held for a code, his prompts, each call that ran |
| Send records | `~/.synthesis/v5/approvals/`, read only: the sends ledger, `granted.jsonl`, `sends/batches/` | Which call went and how (approval, window, batch), the digest each typed code granted, each batch's entries |
| Daily plans and notes | Every Markdown file of each knowledge root but `drafts/`, `transcripts/` and `voice-learning/`: a `Draft <id>:` (or `Draft <id> —`) heading with a fenced block | The draft he was shown; its `**Sent:**` marker (or a struck or SENT heading) and the Slack TS it names; the TSes under "On your behalf", which an agent sent |
| Slack transcripts | `transcripts/slack/` of each knowledge root, in the Slack sync's format | The message at a sent marker's TS, and which root holds each channel |
| Drafts folders | `drafts/` of each knowledge root, with its git history | Each version of a draft file, and the sent marker of the last |
| Gmail (`--gmail`) | Through the workspace-mcp connector, only threads holding an agent's draft | The message he sent from the draft (`scripts/voice_gmail.py`) |

A session is read whole only when its records, or a long result kept beside them, carry a hold, or the send records
name it. Sub-agent sessions are read for their held codes, which are counted and not kept: the principal answers a
sub-agent's hold in its parent's session, so its versions cannot be told apart from its own record.

## The decision point

One JSON object per version shown, written with sorted keys:

| Field | Holds |
|---|---|
| `format`, `id` | The shape's version (1), and `dp-` with 16 hex characters of the SHA-256 of its source and pointer |
| `source` | `session`, `batch`, `daily-plan`, `drafts-folder` |
| `harness`, `session`, `workspace` | Where a session's version was shown; the workspace of its session or file |
| `unit`, `routed_by` | The knowledge root it is written to (its folder name), and how that was decided (Routing) |
| `lane` | `agent` (the guard released it), `principal` (he sent it himself: a draft tool's, a plan's) or `unknown` |
| `channel`, `tool`, `person_facing` | As the guard reads the call (`sends.channel`, `guards.to_a_person`) |
| `conversation` | The ids that name its conversation: the place and thread (`channel_id`, `thread_ts`, `thread_id`...), else its recipients |
| `relation` | Left empty: the relation class is a label, set later |
| `shown` | `text` (the call's prose: each string not an address, account, id, time or format), `input` (the call word for word), `code`, `digest` (the guard's `approvals.digest("send", ...)`), `at`, `pointer`, `verified` |
| `response` | One of the classes below |
| `his_words` | His prompts after it (Chains and his words), each with its pointer and the lines he quoted, by place |
| `next` | The id of the next version of the same conversation, in a chain |
| `sent` | What went out: `text`, `input`, `how` (`approval`, `window`, `batch:<digest>:<entry>`, `by-hand`), `at`, `ledger` (`<day>/<id>`), `pointer`; empty when nothing went or what went is not on this Mac |
| `draft` | For a draft tool: the draft the guard released, since what he sent from it is in his mail |
| `rule_origin` | The rule a rule-origins line names for it, or empty |
| `context` | Pointers to the thread it answers (a Slack TS and channel, a Gmail message), never the words |

`shown.verified` says where the shown text comes from: `record` (the call itself), `grant` (a Codex version whose
script settled no text, taken from the call its code let through, whose digest the grant holds) or `order` (the
same, where the prompt that typed the code typed no other and no other version of that tool came between).

## Responses

| Class | How it is told |
|---|---|
| `approved-unchanged` | The identical call went on his code (the ledger's `approval`); a batch entry that was spent; a plan's draft whose sent message is the same words |
| `edit-requested` | His words came after it, then a new version of the same conversation |
| `superseded` | A new version came with no words of his between (the agent revised, or a drafts folder's later commit); or an agent sent other words than a plan's draft |
| `expired-reasked` | The identical call was shown again under a new code: the first had expired (a retry inside the 15 minutes keeps its code and is no new version) |
| `replaced-batch`, `replaced-window` | The conversation's next send went by a batch or a send window, whatever its words |
| `edited-himself` | A draft he sent himself in other words: a plan's, a drafts folder's, a Gmail draft's |
| `dropped` | Nothing of that conversation followed: no send, no new version |
| `unresolved` | Marked sent, but the sent message is not on this Mac; or a drafts folder's last version with no sent marker |

Feedback is not a policy label: an approved version can still break a rule, and a dropped one may have been dropped
for a wrong date. These classes say what he did, not why.

## Chains and his words

Versions of one session that share a conversation form a chain through `next`. His words on a version are his
prompts after it until that conversation's next version or send, within the hour and at most five: agents show
several drafts in a row and he answers them together, so a prompt can belong to more than one version. A line of
his prompt that opens with `>` is someone's words he quoted: it is left out, and `quoted_lines` gives its place in
the prompt the pointer names. A version shown in two records (a resumed or forked session copies its history) is one
point: the copy something followed is kept, and a chain that led to the other leads to it.

## Routing to deletion units

A point goes to the knowledge root that sits in its conversation's workspace folder (`knowledge_roots` in the
config, else each `~/workspaces/*/ai-knowledge-*`). For a session's version, in this order:

1. a thread, channel or address on the `--preserve` list: the `--personal` workspace's root (`preserve`);
2. the account the call acts as, where `account_routing` names its workspace (`account`);
3. a Slack channel the synced transcripts of exactly one root hold (`slack-channel`);
4. the session's workspace (`session`).

For a plan's or drafts folder's draft: the preserve list; the root whose transcripts hold its sent message, else the
workspace whose Slack domain (`slack_workspaces`) its links name (`conversation`); else the file's own root (`file`).
A workspace with no single knowledge root leaves the point `unrouted`: counted, never written. The send records'
own count is by the sending session's workspace, as the inventory counted them.

## Third parties' words

No field copies another person's words. A session's version is the agent's call; a tool result that read the thread
is not read into it. A plan's draft is the fenced block, not the message it answers, which `context` names by TS. A
transcript's message is copied only when its author is the sender its marker names (`by Pat` is `Pat Principal`) or
a `--principal-name`. In Gmail, his message's words stop where its quoted history begins, and every other message
of the thread is a pointer.

## Codex code-mode scripts

Codex records a call its code-mode script made only once it ran; a call the guard held leaves the script's text and
its output. `scripts/voice_codex.py` reads the held call's argument from the script's literals as JavaScript reads
them, and guesses nothing: a name counts only when it is bound once to literals and never assigned or changed, and an
argument read from a file, a loop, a function or a spread gives no text. Such a version takes the text of the call
its code let through, where the grant's digest or the order of prompts settles it (`shown.verified`); else it is
counted under "shown in a script, its text not in the record".

## Gmail

`scripts/voice_gmail.py` takes each point of an email draft tool, finds its thread (the one its call names, else the
first of his sent mail under the draft's subject from that day), reads it through the connector
(`get_gmail_thread_content`, body format "text"), and pairs the draft with the first message from one of his
addresses (`account_routing`) dated at or after it: `approved-unchanged` for the same words, `edited-himself` for
others, his lane. A thread that cannot be read leaves the point as it was and is counted.

## The counts

The report gives, for the days asked: the codes of versions shown in main sessions (the distinct codes of the guard's
holds, every tool) and those held only in sub-agent sessions; the send records by how and by the sending session's
unit; daily-plan draft blocks, those marked sent, those with a Slack TS (how many distinct, and how many a transcript
names) and those paired; drafts-folder files and
those kept (more than one version, or a sent marker); decision points by source, response, source and response,
unit, channel, harness and route; and why the rest was not harvested:

- not a message to a person (calendar, documents, tickets, pull requests), as the guard reads the call;
- typed into a page or an app by the browser or computer use: its words are typed actions, not one call's text;
- an iMessage held in a shell command, or sent by the messages sender: it reads its text from a file the command
  names;
- a shell command held as a send, a send by a shell command (posts and comments);
- shown in a script, its text not in the record; a held script that names no send of its own; shown, its call's
  input not an object;
- a send the ledger records with no call in the record (its session's record no longer holds it);
- refused by the guard's own rules before it was shown: no version reached him;
- the same version in another session's copied record;
- a drafts-folder file with one version and no sent marker; a file that could not be looked at or read;
- marked sent but not paired, kept as `unresolved`: with no Slack TS; its TS in no transcript; its TS in a
  transcript line that is no message in the Slack sync's format (a note or a summary of it, whose words cannot be
  told from the message's); or the message at its TS not the sender's.

## Writing

`--write` writes, for each unit, `voice-learning/decision-points/<YYYY-MM>.jsonl` (the month of `shown.at`, points
sorted by time and id) and `voice-learning/harvest.json` (the format, the unit, its points by source, the archive's
export time). What a file holds stays; a point of the same id is replaced; each file is written beside itself and
moved into place. The same records give the same files, byte for byte. Nothing is written for an unrouted point,
and nothing anywhere else.

## Known limits

- The archive holds what was exported: turns since the last export are read once `synthesis sessions export` runs.
- A send window's send and a shell command's post carry no version: they show no code.
- Browser, computer-use and messages-sender sends are counted, not kept (The counts).
- A plan's draft without a fenced block is counted, not kept; a sent marker is paired only with a message the
  transcripts hold in the sync's format.
- His relation to the recipient, the label of each edit and the reason behind it are set by the labeling step, not
  here.
