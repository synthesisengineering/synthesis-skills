# Channels, gates and sending

What each channel discloses on its own, the three gates every message passes, how email and other posts are built and verified, and the related skills, as written in 3.1.2. Signature-link rendering stays in SKILL.md. The section on attachments is newer: it came with the outbox.

Contents:
- Channel disclosure is a fact, not a preference
- Three gates: reply history before composing, voice and anti-slop before drafting, with the recipient read and work done for the reader, relevance and grounding at send time
- Email construction and verification, and other human-readable posts
- Attachments: stage the file in the outbox first
- Related

## Channel disclosure is a fact, not a preference

Whether a channel forces visible disclosure when an agent performs the send is a property of that channel — verify it, don't assume it.

- **Slack forces it.** Slack's agent/bot connector auto-stamps a visible "Sent using [agent name]" tag the instant an agent, not the human, performs the send. No signature wording removes it — it's platform-level. Write the persona's signature to pre-explain the tag, since it will appear regardless.
- **Most other channels don't.** Email the human sends by clicking "send" on an agent-drafted message carries no platform tag — the send action was human. A direct API send frequently carries none either, but that varies by provider. Where nothing is forced, disclosure is governed by the lane, not the channel.
- **Check, don't guess.** Connector behavior changes with product updates. Verify each channel's current behavior before designing a signature around an assumption carried from another channel, or from memory.

## Three gates

The lanes say *what* to disclose. These gates protect the *work* underneath the disclosure — a message can be honestly labeled and still be wrong, stale, or off-voice. All three are substance, not enforcement. `synthesis-message-guard` (below) enforces what a machine can check — the register and format scan, and the principal's approval of the exact call — but no approval shows whether the thread was read, so running the gates stays the composing agent's job.

### 1. Reply-history gate — before composing

Before drafting any reply, or any message that continues an existing topic: read the entire thread, including the quoted history under the latest message — the thread's own tail is a primary source, and every prior position the principal took in it constrains what the reply may say. Search prior correspondence for the recipient AND the topic, across every mailbox and channel the principal actually uses. A zero-result search is never evidence of absence — prove the search tool still works with a query known to return results before trusting any null.

### 2. Compose-time voice & anti-slop gate — before staging or presenting a draft

Load whatever voice/style skill governs the principal's correspondence register before writing a word — their own private voice rules, or the general-purpose public catalogs (`synthesis-content-quality` and `synthesis-writing-pitfalls`: AI-cadence patterns, disproportionate praise, apology overuse, aphorism-pivot closers). Grounding is necessary but not sufficient — a factually accurate draft that reads as slop still damages the relationship the message exists to serve. This gate matters most in the bot lane, where the agent's words carry the principal's name; in the assistant lane the principal's own authorship is the voice gate.

### Recipient read

The recipient of a support form, a direct message or a letter is the person who will receive the outgoing words. Even when a private approval card is the first place the principal sees them, prepare its message through the same recipient read. Put the returned body in the card verbatim. A card asking for an ordinary decision about the principal's own work has no outside recipient.

Before the first review, start with exactly what the recipient can see in the addressed message and their own visible thread. Leave linked and attached material closed. Identify why the message is arriving, why it reached that person and what action the reader would infer. Check whether the draft makes a possible event sound like a present fact. Preserve a genuine invitation as optional and a heads-up as informational. Where it tells of work done for the reader, ask whether they can use it: see [work done for the reader](#work-done-for-the-reader). For a reader new to the context, the opening must say why now and why these readers before any example, and, when the message introduces something, what it is and how it helps: see [a reader new to the context](#a-reader-new-to-the-context).

Carry the result with the exact text and its audience through saving, filing and approval. Reread the stored draft on return. If the text, its introduction, the recipients or the relevant thread have changed, repeat the read before presenting or submitting the new version. When a read is missing or exposes a problem, correct the proposed version before offering it as ready. Show an existing original verbatim and keep a proposed edit visibly separate. A successful editorial read needs no second confirmation from the principal. Their ordinary send approval and provider readback still apply.

Run `synthesis sends reader-view CURRENT --reader RECIPIENT` for each addressed person. The result gives them the exact body and only their own relevant earlier conversation. After the individual readings, `synthesis sends checked-draft CURRENT --readings READINGS` returns the body for presentation, filing or submission for approval. It stops when a reading is missing, calls for revision, finds that its reader can't use the work yet or describes an earlier draft. Refresh CURRENT from the saved draft and thread before relying on a prior reading. Keep the writing check separate from the provider’s dispatch and delivery receipts.

When revising a reply for timing, tone or brevity, compare the requested change with the saved original before showing it. Keep the source passages a recipient needs under `revision.retain`. Ask a fresh reader how the people, names and actions connect. A quoted line from the recipient's own earlier exchange can supply a relationship that the revised reply leaves implicit. Record the comparison under `retained_facts` for that person. If the relationship appears only in the original or sender's notes, restore it to the visible draft and repeat the read.

### Work done for the reader

A message that tells its reader of something made, changed or fixed for them, or of a change they asked for that is still to come, waits until they can use it in the place they would go for it: the change is live at the address they open, or the file is where they look for it. A test on someone else's machine, a ticket, a named owner or a date gives them nothing to use, and they have to be written to again. An answer that the change won't be made waits for nothing.

1. Finish the work, up to the release or deploy that the principal decides on. What a colleague asked for is built only on the principal's yes ([a colleague's request](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.1/skills/synthesis-project-management/references/coordination.md#a-colleagues-request)).
2. Write the reply as it will read once the work is there: what the reader can do, and where.
3. Bring the principal both as one decision: what the release changes, and the reply word for word ([ask once](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.1/skills/synthesis-agent-guardrails/references/one-decision.md)). A message goes out within 15 minutes of its approval, so when the release and its check take longer, put the reply in a batch of one with `synthesis sends batch`, which stays open for 12 hours.
4. After the release, look at the work where the reader will: at the address they open, with the access they have. When it doesn't work there, fix it before anything is sent.
5. Send the approved reply.

The recipient read checks this. Each reader is asked whether they can use the work now (`usable`), and answers from the message alone. When they can't, the verdict is `waits`, and `checked-draft` returns the draft to the chat that wrote it. The principal is not asked about it.

Four kinds of message go before the work is done. Name the kind as `why`, under `first` in the private working copy:

- `outage`: something the reader relies on is down or wrong.
- `question`: the work can't go on without the reader's answer.
- `receipt`: the reader needs to know now that their message arrived.
- `asked`: the principal said, in their own words, to share this one early.

Each says what is still open. Give those exact words of the body as `open`:

    "first": {"why": "receipt", "open": "Your export doesn't show the dates yet."}

A `waits` then passes. The field is private: the reader never sees it, and naming it calls for a fresh read. The work stays on its list until it is delivered, and the reader hears of it then.

### Prepare and check the exact draft

Use the core command with a private working copy before returning a new or saved draft. Put the exact text in `body`. In `recipients`, map each addressed identifier to the earlier messages visible to that person in this thread. Use an empty list for a new thread, a new top-level post or a new email. Optional fields are `subject`, `attachment_names`, `channel`, `account`, `thread`, `first` for a message that goes before the work it tells of is done ([above](#work-done-for-the-reader)) and, for a reader new to the context, `introduction` (below). Earlier messages count only when `thread` names the conversation they are in; channel history the reader may have scrolled past is not a thread. Keep sender notes in the private brief.

    synthesis sends reader-view current.json --reader sam@example.com

Give one independent reader just the returned `view`. For a reader who shares the thread, ask what prompted the message (`trigger`), why this person received it (`recipient`), what they would do (`action`), what is established or conditional (`event_status`) and whether they can use what was done for them (`usable`, in the words the command returns under that name). For each, record an `answer` and an exact `quote` from the body, subject or their visible conversation. For `action`, `event_status` and `usable`, a null quote can accompany a finding such as “no action requested” or “it tells of no work done for me.” Compare the reading with the sender’s intent before marking it ready, and `usable` with what will be true when the message goes out: a reader who expects to find what won’t be there was misled, and one who can’t tell needs the message to say.

Use the returned `questions` for that recipient. A reader new to the context gets four more, set out in [a reader new to the context](#a-reader-new-to-the-context).

Keep the returned `draft_sha256` at the top of a private JSON object. Its `readings` maps each addressed identifier to that reader’s `view_sha256`, answers under `reading`, and a `verdict` of `ready`, `revise` or, when only the work is missing, `waits`. A saved draft can reuse a passing reading when the content, audience and relevant thread match. Refresh each recipient’s current view when bringing it back.

    synthesis sends checked-draft current.json --readings readings.json

After saving a plain-text body, read the actual file back against the current draft and its recipient readings.

    synthesis sends checked-draft current.json --readings readings.json --filed-body saved-message.txt

A match returns the draft fingerprint, the SHA-256 of the filed UTF-8 bytes and their length. A changed word or line
ending requires checking which copy belongs in the file. A changed audience or conversation requires current readings.
For a provider draft, verify its subject, recipients, thread and attachments in the provider as well.

For a revision with facts to retain, add `revision` to the private working copy. Store the earlier `original` and the author's `request`. Under `retain`, map a short exact passage from the original to the phrases that carry its meaning in the new text or the audience's prior conversation. An empty list records that a fact still needs an explanation. Choose phrases that establish the relationship. Two names or links alone leave that relationship open.

Give the reader only their `view`. Ask what the people, tools and decisions in it have to do with each other and what action follows. Compare the reader's answer with the original. In that person's reading, `retained_facts` maps each source passage to the reader's `answer` and an exact `quote` they could see. The quotation must include one of the phrases that establishes the fact. If a reader knows two names mean the same thing but cites two web addresses, ask which visible sentence tells them that. When the answer comes from the recipient's own earlier exchange, the new message can stay short. The original, edit request and expected facts stay private to the editor.

Use the returned body for presentation or filing. A failed check returns no body. Keep the saved original intact and prepare any proposed revision separately. The command validates the recorded findings against the supplied current view. The reader and editor still make the judgment about what the words mean. None of the commands transmits correspondence.

#### A reader new to the context

A reader is new to the context unless the draft names its `thread` and that reader can see earlier messages in it. A new top-level post in a channel, a new email and a person added to an existing thread are all new readers. Their read asks more than those five questions, because nothing they have seen explains what the message is about.

For a new reader, the opening must say, before any worked example, story or demonstration, what prompted the sender to write now and what experience or responsibility makes the message useful to these particular readers. When it introduces something these readers have not seen (a product, tool, project, proposal or change), the opening must also say what it is, in plain words (the kind of thing, not only its name), and how it helps them and whose problem it solves. A request, an answer passed on or a thank-you introduces nothing: its reasons are its whole opening, and it owes no sentence on benefits that a careful writer would not write. The opening is the subject and the body's first paragraph after a greeting line such as “Hi team,”, up to its sixtieth word; a message of sixty words or fewer is read whole, so all of it is the opening. Words further down a longer message never rescue its opening. Then define each name the reader may not place (a product, project, team, person or acronym) in the paragraph where they first meet it. A message that opens with an accurate example and explains a secondary feature further down fails: its reader can retell the example and still not know what the product is or why this group received it.

Before asking for the read, write what the opening answers under `introduction` in the private working copy: under each of `introduces`, `benefit`, `trigger` and `recipient`, the exact words in the opening that answer it; under `names`, each name new to these readers mapped to the words that define it. When the message introduces nothing new, leave `introduces` and `benefit` as empty lists: give both or neither. `trigger` and `recipient` always need words; if none in the opening answer them, the message is not ready, so revise the opening first. `reader-view` refuses a new reader until the introduction is there, and refuses one whose words are not in the opening or not in the message at all, one with no words for why now or why these readers, one that introduces something without saying how it helps, or one that names the product without saying what kind of thing it is.

    "introduction": {"introduces": ["a dock-booking app"],
                     "benefit": ["a driver can book a loading slot from a phone instead of calling the desk"],
                     "trigger": ["the winter schedule starts on Monday"],
                     "recipient": ["your shift books the most late-ferry slots"],
                     "names": {"Dockwren": ["a dock-booking app"]}}

A new email that reads “Are you free Thursday at 2 for 30 minutes on the budget numbers? You own them, and the packet is due Friday.” introduces nothing:

    "introduction": {"introduces": [], "benefit": [], "trigger": ["the packet is due Friday"],
                     "recipient": ["You own them"], "names": {}}

Give the independent reader the returned `view` and these questions, word for word. The reader never sees the introduction.

- `introduces`: What does this message introduce that you had not seen: a product, tool, project, proposal or change? Say what kind of thing it is in plain words, not only its name, and quote the words in the opening that tell you. A secondary feature, a detail from further down or a name you recognize is not the explanation. Give a null quote when it introduces nothing new, as a request, an answer or a thank-you does.
- `benefit`: If it introduces something, how does that help you, and whose problem does it solve? Quote the words in the opening, or give a null quote when it introduces nothing. If you had to work it out from an example, record `revise`.
- `trigger`: What prompted the sender to write now? Quote the words in the opening. An event inside an example is never the occasion for writing.
- `recipient`: What experience or responsibility makes this useful to you and the others who received it? Quote the words in the opening. A restriction on forwarding, a confidentiality line, a greeting or your address says who may see the message, never why you received it.
- `names`: Which names could you not place? For each, quote the words, in the paragraph where you first meet it, that tell you what it is. A name explained only later, behind a link or in an attachment is not defined.
- `example`: Where does the first worked example, story or demonstration begin? Quote its first words, or give a null quote if there is none.
- `action`: What would you do? An optional invitation is optional: record it so, and give a null quote when nothing is asked.
- `event_status`: What is established, and what is still conditional?
- `usable`: the words the command returns under this name.

Record `names` as an `answer` and a `defined` object that maps each name to its quotation; every other answer has an `answer` and a `quote`. `checked-draft` returns no body for a new reader when an answer to `trigger` or `recipient` has a null quote; when an answer to any of the four rests on words outside the opening or after the point where the reader says the example begins, or lacks the sender's own words for it; when the reader quotes an introduction the sender did not state, or gives a null quote where the sender stated one; when a name the sender listed is missing from `defined`; or when a name's quotation does not hold its first use and the sender's defining words within one paragraph. The sender and the reader must point to the same words. A matching quotation is necessary, not sufficient: the reader still records `revise` when the words do not answer the question asked, and the command can tell an example from an introduction only where the reader marks it.

Neither the review nor the editor adds a request. A message that asks nothing passes with a null `action` quote, and an invitation such as “if you would like a walkthrough, reply here” stays an invitation: never turn it into a deadline or a demand, and never fail a message because its invitation is optional.

A reply in a thread the reader shares needs none of this: their own earlier message can supply the occasion and the reason, as when “Which crate holds the brass hinges?” is answered with “The short crate by the loading door.” The same reply to someone added to the thread, or saved without its thread, is a first contact, and it fails until it says what it answers.

### 3. Pre-send relevance & grounding gate — at send time

Approval of text is not approval of staleness. Immediately before transmitting: re-read the target thread or channel live — never from local transcripts alone — and check whether anyone has replied or moved the topic since composing. Re-verify every factual claim the message makes; one that says something now works for the reader is verified where the reader uses it ([work done for the reader](#work-done-for-the-reader)). A draft that has been sitting in an approval queue or drafts folder for more than about a day needs a full re-gate, not a glance. The verdict is always one of three: send, revise, or withdraw.

## Email construction and verification

### Recover a staged message

Keep composition, a read-only check of the saved draft, and the final sending action separate. An image upload,
a layout assertion and a Send click in one browser script spend approval on the entire script as soon as it
runs. A corrected script is a different call. Where the connector accepts a complete message in one call,
review that exact text, audience and immutable attachments. The sending hook checks the approval at dispatch.
If a separate read fails earlier, it can be repeated while the send has yet to start.

#### Track one send across interruptions

Use the [sender command](../scripts/track_delivery.py) when one authenticated transport controls every
attempt to send a Gmail draft or complete a Slack share with one file. It records whether dispatch could
have started. It makes no provider calls and cannot grant, extend or restore approval. An independent
browser click or a send through another client falls outside its record. If either could have happened,
check the provider before taking any further action.

Keep each immutable review under a distinct name in one persistent private folder on the sender's machine.
All workers must use that folder. The command manages `.delivery/attempts.sqlite3` there. It stores
fingerprints, phases and provider IDs. Keep the original evidence private and intact. Never start a new
record to recover an earlier attempt, including after a move, a missing record or a damaged database.

Use the [recipient read](#recipient-read) before presenting the message. The sender checks the same
`CURRENT` and `READINGS` inputs again against the provider review. Include `--filed-body FILE` on every
check if you filed the text. A first contact needs a reading of the context visible in the message.

- For Gmail, set `channel` to `gmail`, `account` to the mailbox and `thread` to the draft's thread ID.
  Include each To, Cc and Bcc address in `recipients`, the exact subject when present and all MIME filenames
  in order. Repeat `--reader CURRENT READINGS` for each plain-text and HTML body in MIME order. Use the
  decoded text with its original line endings, including the HTML markup for an HTML part. Base findings
  on what the recipient can see when it renders. If filed, supply one `--filed-body FILE` per body in that order.
- For a Slack group post, use the channel ID as both `channel` and the addressed key in `recipients`.
  Set `account` to `TEAM_ID/ACTOR_ID`. Set `thread` to the parent timestamp for a reply and omit it for a
  top-level post. Put the exact comment in `body` and the file's name in `attachment_names`. Verify who can
  see the channel live. The command checks the channel ID and cannot establish its current membership.

From this skill's directory, register the review before any possible dispatch. After staging, supply the
authenticated [provider capture](#compare-provider-evidence) as `STAGED`. For Gmail it contains only
`profile` and `draft`. For Slack it includes the accepted upload and the exact proposed share.

    python3 scripts/track_delivery.py start REVIEW --reader CURRENT READINGS
    python3 scripts/track_delivery.py check REVIEW STAGED --reader CURRENT READINGS

After an interrupted check, run `python3 scripts/track_delivery.py status REVIEW`. If it returns
`BEFORE_DISPATCH` and the sender can rule out other attempts, repeat the read with fresh evidence.
`STAGED_MATCH` means the saved draft or uploaded bytes and destination matched. A changed message,
audience or file needs fresh review and approval. The guard owns expiry and withdrawal.

At the point where the sender has verified the exact approval and is about to submit, check the current
provider state again. Use the fresh capture and the same reader inputs. The sender must bind the actual
submission to that checked revision or file and destination.

    python3 scripts/track_delivery.py attempt REVIEW STAGED --reader CURRENT READINGS

Only the worker receiving exit 0 **and** `ATTEMPT_RECORDED` from this invocation may proceed to the
one guarded submission. Even a lost reply from this command leaves the operation uncertain if the record
committed. A second worker cannot enter the same attempt. If the command fails or the sender stops here,
inspect `status`. Never infer an unused approval from a matching draft or a successful upload.

When the provider acknowledges submission, save its ID immediately with `ack`. Supply a private JSON object
containing only the original `review_sha256` and Gmail's `sent_id` or Slack's `ts`. If the acknowledgment
was lost, skip `ack` and collect the complete search described below. In either case, check the actual delivery.

    python3 scripts/track_delivery.py ack REVIEW RECEIPT
    python3 scripts/track_delivery.py readback REVIEW FRESH_PROVIDER_CAPTURE

`RECEIPT_RECORDED` still needs readback. Only `DELIVERY_MATCHED` closes the operation. An incomplete or
ambiguous result leaves it open for another read. Once dispatch could have started, the sender never retries
the send. Use `status` to recover the recorded outcome after a restart.

#### Compare provider evidence

The sender command uses the [delivery verifier](../scripts/verify_delivery.py) and maintains the attempt record
automatically. For an independent comparison of a transport's existing records, run the verifier with the review,
the sender's attempt record and a fresh provider read, in that order. Before asking for approval, give it
the review and `--fingerprint --explain`. It checks the saved draft or file bytes and prints the review digest
and the provider evidence the sender will need if the response is lost. Use `--fingerprint` alone for the digest.
An incomplete review returns `EVIDENCE_INCOMPLETE` and exit code 1. Correct the capture before requesting approval.

For Gmail, `unique_original_message_id_in_sent` calls for an exhaustive Sent read that finds one message
with the original Message-ID and matching contents. If the original has no usable unique Message-ID,
`acknowledged_sent_id_required` means the sender must retain Gmail's sent-message ID and read that message back.
If the receipt is lost too, leave delivery unresolved. For Slack, `allocated_files_in_conversation` means the
sender must save every authenticated upload ID before completing the share, then read back the post and files
in the reviewed conversation. Capturing a review neither grants approval nor establishes that anything was sent.

Add `--explain` to a comparison to get its status and reason names as JSON. For example,
`draft_revision` and `message_bytes` mean the saved draft changed since review. A Slack result can
identify a changed channel, text or file. After an attempted send, `post_readback` means the read
has yet to identify that particular post. An incomplete capture reports `incomplete_capture`.
The output contains fixed labels and omits addresses, message text, identifiers and file contents.

- **Review.** For Gmail use `service: gmail`, the authenticated `account` and the full Gmail `draft` response
  including its ID and `message.id`, `threadId`, `labelIds` and base64url `raw`. For a plain Slack post with
  files use `service: slack`, authenticated `team` and `actor`, `channel`, `thread_ts` (empty for a top-level post),
  exact `text` and ordered `files`. Each file has its `name`, display `title`, byte `size` and lowercase `sha256`.
  Include its bytes as standard `content_base64`. The verifier recomputes its length and digest on both reads.
  Store these captures privately. Capture additional sharing or rendering features separately if the tool
  cannot represent them. Such a post needs its own review.
- **Attempt.** The sender's own record binds `review_sha256` and its dispatch phase. Use `before-dispatch` only
  when control stopped before the sender was entered. A matching saved draft, an exception from a combined
  browser call, or the absence of a response cannot establish that. Use `attempted` or `uncertain` once a submit
  may have been made. Retain an acknowledged Gmail `sent_id` or the authenticated Slack `allocated_file_ids` and
  acknowledged post `ts` when available. Keep signed upload URLs out of records.
- **Observation.** A fresh `phase: staged` read uses the same fields as the review. A Gmail `phase: delivered`
  read supplies the account and complete `message` fetched from Sent. If the send response was lost, search
  the same mailbox and thread for the original unique Message-ID and include all `matching_sent_ids` and
  `search_complete`. A Slack delivery read supplies its team, actor, channel, thread, text, `ts` and each actual
  file's ID, name, title, size and digest verified from its bytes. If the post timestamp was lost, include
  `matching_post_ids` and `search_complete` from the exact conversation and allocated files.

For one Slack file, the authenticated sender can check the uploaded bytes before it shares them.
Use `--provider-readback` with a `phase: staged` capture and the sender's own record that it stopped
before calling completion. Slack has already received the bytes at this point. The private capture
ties the allocation and upload to the prepared share.

- `auth` holds the successful `auth.test` result. In `allocation.request`, keep the connector's
  `filename` and `content_length`. In `allocation.response`, keep `ok`, `file_id` and
  `upload_url_sha256`, computed from the exact signed URL when the provider returned it.
- In `upload`, record the HTTP `status`, the SHA-256 of the URL actually requested as `url_sha256`,
  and the exact raw bytes posted as `content_base64`. Keep the signed URL itself out of saved records.
- In `prepared_completion`, keep the connector arguments for the intended share. These are `file_id`,
  `channel_id` and, where used, `thread_ts`, `title` and `initial_comment`. The attempt record carries
  that same file ID in `allocated_file_ids`.
- If completion was attempted or its result is uncertain, use the conversation and file readback
  described above. An HTTP 200 on the byte upload establishes receipt by Slack. The separate completion
  call shares the file and can be made only once. [Slack upload](https://docs.slack.dev/reference/methods/files.getUploadURLExternal/)
  · [Slack completion](https://docs.slack.dev/reference/methods/files.completeUploadExternal/)

`STAGED_MATCH` describes the supplied captures. Confirm the sender's current pre-dispatch state and the
original grant's validity before returning to the guarded send. A content or audience change needs a fresh
review and grant. `READBACK_REQUIRED` and `EVIDENCE_INCOMPLETE` keep the send on hold.
`DELIVERY_MATCHED` closes it with the provider receipt. These statuses compare supplied evidence. Only a
trusted sender can establish dispatch and only the authenticated provider can establish delivery.

Use `--provider-readback` when the authenticated sender supplies the original API responses.
Give the same review and attempt, followed by one private JSON capture. The verifier reads local files
and prints its verdict. Keep provider responses, MIME content, private URLs and file bytes in private storage.

- **Gmail.** Capture the mailbox profile and its raw draft for a pre-send check. After an acknowledged send,
  read the returned message ID in raw format. After a lost response, list Sent with the reviewed Message-ID
  (or the entire Sent label), including spam and trash. Follow every page, fetch the raw message for each
  result and read the profile again. The mailbox history must agree across the search. The verifier checks
  the thread, the complete reviewed message and the uniqueness of the match. [Capture fields](../scripts/gmail_observation.py)
- **Slack.** Keep the sender and workspace from `auth.test` and the file IDs from slot allocation.
  Read the post in the reviewed channel or thread and read each file through `files.info`. Supply the
  bytes downloaded from that file's original private URL. When completion returned no post timestamp,
  follow every conversation page covering the files' creation through the readback. A second share of the
  same file leaves the outcome open. [Capture fields](../scripts/slack_observation.py)

A Gmail tool that accepts just a draft ID cannot bind a mutable draft at dispatch. Slack's separate slot
allocation, byte upload and completion tools do not carry one another's authorization. A connector that handles
all three under one reviewed operation must bind the destination and file bytes, keep the allocated ID, and
reconcile the actual share before any retry. Use each exposed tool's normal guard when the connector offers
only separate calls. For Slack's three, a reviewed batch does this binding: an entry that names its file takes one
code for the bytes and the post ([a Slack post with its file](../../synthesis-message-guard/references/config.md)). [Gmail draft lifecycle](https://developers.google.com/workspace/gmail/api/guides/drafts)
and [Slack file completion](https://docs.slack.dev/reference/methods/files.completeUploadExternal/).

Check which operation actually shares the file. In the Slack connector, `slack_send_message` takes a
`draft_id` to delete the draft after posting. Its message arguments have no attachment field.
`slack_send_message_draft` can attach files already uploaded without a channel. For a direct share,
`slack_complete_file_upload` takes the allocated file ID, destination, message as `initial_comment`,
and optional thread. Use the approved account and check the resulting post and file together.

### Check the position of a staged inline image

In a read-only browser evaluation, select the editable body of the draft you reviewed. Scope the selection
to its composer and exclude the quoted conversation. Pass all matching bodies to the function below. Build
the expected sequence from the approved draft. Each paragraph has its exact text and ordered pairs of
link text and target. Each image has its approved alternative text. This example places a map between two paragraphs.

```json
[["p","The west path is open.",[]],["img","West path on a map"],["p","See the map.",[["map","https://example.invalid/map"]]]]
```

```javascript
function stagedImageLayout(bodies, reviewed) {
  if (!bodies || bodies.length !== 1 || !Array.isArray(reviewed) ||
      !reviewed.some(row => Array.isArray(row) && row[0] === 'img')) return 'LAYOUT_UNVERIFIED';
  const body = bodies[0];
  const seen = [];
  let paragraphText = '', linkCount = 0;
  for (const node of body.querySelectorAll('p, img')) {
    if (node.tagName === 'IMG') {
      const alt = node.getAttribute('alt');
      if (!alt || !alt.trim()) return 'LAYOUT_UNVERIFIED';
      seen.push(['img', alt]);
    } else {
      const text = node.textContent;
      if (!text.trim()) continue;
      if (node.querySelectorAll('img').length) return 'LAYOUT_UNVERIFIED';
      const links = Array.from(node.querySelectorAll('a'), a => [a.textContent, a.getAttribute('href')]);
      if (links.some(link => !link[1])) return 'LAYOUT_UNVERIFIED';
      paragraphText += text;
      linkCount += links.length;
      seen.push(['p', text, links]);
    }
  }
  if (body.textContent.replace(/\s/g, '') !== paragraphText.replace(/\s/g, '') ||
      body.querySelectorAll('a').length !== linkCount) return 'LAYOUT_UNVERIFIED';
  return JSON.stringify(seen) === JSON.stringify(reviewed) ? 'LAYOUT_MATCH' : 'LAYOUT_CHANGED';
}
```

The function reads document order in one pass and returns only a status. It supports an image on its own
line, including inside an otherwise empty paragraph. Mixed image and text inside one paragraph calls for
a separate inspection. A match covers paragraph text, inline-image order, descriptions and link targets.
Verify the account, draft ID, saved revision and image bytes through the authenticated draft read. Keep the
sending action separate so a failed inspection can be repeated before the user’s send approval is spent.

Use HTML paragraphs by default and avoid rendered line breaks inside prose
paragraphs. The principal may explicitly choose plain text or intentional line
structure through the message-guard owner's formatting policy. This choice
never changes authorship lanes, exact-text approval, disclosure or recipient
checks. Follow the principal's private transport restrictions when present.

Load `synthesis-message-guard` for construction and approval. Ground every populated
alternate part, then freeze the final recipients, subject, every body part, thread fields
and attachments before the call: the principal's approval binds that exact call, and any
change needs a new approval. After an approved draft/send, read it back through the
transport and preserve the message ID and provenance. Do not call a synthetic MIME
roundtrip a native send, a filed draft or delivery confirmation. Route changes to the
guarded tool list (`send_tools`) to the existing configuration owner, preserving
unrelated hooks and non-email workflows.


Other human-readable correspondence follows the same overridable default for
paragraphs: the guard refuses a line break inside a paragraph on every chat message,
while list items, quotes, table rows and fenced code keep their lines. Read each
authorized post back through its transport. Intentional poetry and address blocks
require an owner-approved override (`message_format.allow_line_breaks_in_paragraphs`);
never normalize significant whitespace. Retain post IDs, retrieval evidence and any
missing-readback gap.

## Attachments: stage the file in the outbox first

Stage every file attachment in the outbox before filing the send. The outbox is one
folder, `~/.synthesis/v5/outbox` (`$SYNTHESIS_HOME/outbox` when that is set). Copy the
file there, then attach the copy by its full path: `{"path": "<outbox>/<name>"}`.

Why: a self-hosted mail connector reads a local file only from the folders it was
started to read. workspace-mcp reads its own attachment folder
(`WORKSPACE_ATTACHMENT_DIR`, by default `~/.workspace-mcp/attachments`) and the folders
in `ALLOWED_FILE_DIRS`, where its `start.sh` (in `synthesis-meeting-transcripts`) names
the outbox. It checks the path when the tool runs, which is after the principal approved
the call. A file left in a session's scratch folder was refused there, so the send cost
the principal that approval and a second one. When one attachment can be read and
another cannot, the connector (2.1.0) sends the message without the second.

**Only what the connector reads counts as attached.** It takes each attachment from the
entry's `url`, else the file at its `path`, else base64 `content` with a `filename`, and
from nothing else in the entry. The send guard reads a workspace-mcp `send_gmail_message`
or `draft_gmail_message` call the same way and refuses first: an entry the connector
would not attach as given is blocked before any approval code is issued.

| The entry | What the connector does with it | The refusal says |
|---|---|---|
| Names its file under `file_path`, `filePath` or any key but `path`, or gives nothing to read | Leaves it out of the mail | ``attachment <n> has none of `path`, `content` and `url` `` |
| Gives two of `url`, `path` and `content` | Reads the first of them and never the other | ``attachment <n> gives `url` and `path`: the mail connector reads only the `url` of such an entry`` |
| Gives `content` with no `filename` | Leaves it out | ``attachment <n> gives `content` with no `filename` `` |
| Gives `content` that is not standard base64: the URL-safe letters, a `data:` prefix, wrong padding | Leaves it out, or skips the letters it does not know and attaches other bytes | ``attachment <n> gives `content` that is not standard base64`` |
| Carries an empty `url` | Fetches nothing, and reads no `path` beside it | ``attachment <n> has an empty `url` `` |
| Carries a `url` that is the connector's own download link, `/attachments/<id>`, with no host or on any host (the hosts it serves are in its own settings, which the guard cannot see) | Reads the bytes from a file it saved on this disk, which no approval binds | ``attachment <n> gives the `url` <url>, which the mail connector reads as its own download link`` |
| Carries a `url` it does not fetch: anything but http or https with a host, a `file://` URL or a bare path among them | Attaches nothing for it | ``attachment <n> gives the `url` <url>, and the mail connector fetches a `url` only over http or https`` |
| Carries a `url` whose host only this machine or its network answers: a loopback, private, shared or link-local address (`http://192.168.1.20:8080/plan.pdf`, `http://[::1]:8000/plan.pdf`), `localhost`, a `.local` or `.localhost` name, or a wildcard-DNS name that carries such an address (`http://10.0.0.5.nip.io/plan.pdf`) | Fetches from no such host: records the entry as failed and sends the mail without it | ``attachment <n> gives the `url` <url>, whose host only this machine or its network answers`` |
| Carries a `url` whose host is not an address on the internet: a documentation or a reserved address (`http://192.0.2.7/plan.pdf`) | Fetches from no address that is not global: records the entry as failed and sends the mail without it | ``attachment <n> gives the `url` <url>, whose host is not an address on the internet`` |
| Names a `path` that is a link to a file of another name, with no `filename` | Follows the link and sends the file under the name of the file it leads to, not the name shown in the call | ``attachment <n> is a link, <path>, to a file named <name>, and the mail connector sends a file it reaches through a link under the name of the file a link leads to`` |
| Carries `error` or `_resolved_bytes`, keys the connector writes into an entry itself | Leaves out an entry that carries `error`; takes `_resolved_bytes` before the entry's own source | ``attachment <n> carries `error`, which the mail connector sets on an entry itself`` |
| Gives a `filename` or `mime_type` with a control character (a line break, a tab, a NUL), or not as text | Takes line breaks and NULs out of a filename, so the mail goes under another name than the one shown; leaves out an entry whose name or type is not text | ``attachment <n> gives `filename` '<name>' with a control character, or not as text`` |
| Gives a `content_id` other than letters, digits, `.`, `_`, `+`, `-` and `@`, led by a letter or a digit | Refuses it and leaves the entry out | ``attachment <n> gives the `content_id` '<id>', which the mail connector refuses`` |
| Names a `path` that is not a full path, names no file, or lies outside the outbox and the connector's default attachment folder (`~/.workspace-mcp/attachments`). Another folder a connector was started to read is not counted: the guard runs in the session's process and cannot see what a connector started elsewhere was given, so the file is staged in the outbox | Refuses the file | `the attachment <path> is outside the folders the mail connector reads` (or `is not a full path`, `does not exist`, `is not a file`) |
| Names a file whose name or folder marks secrets (a `.env`, key or credentials file), staged or not | Reads it from no folder | `the attachment <path> is one the mail connector never reads` |

For a file in the wrong place the refusal goes on: ``copy the file into <outbox> (make
the folder if it is missing), give that copy's full path as the attachment's `path`, and
file this send again``. Do that, and make the call again. For a file the connector never
reads it says to leave the file out and tell the principal, since staging it again
changes nothing.

`attachments` itself is a list of such entries, or the JSON text of that list. The
connector refuses the call for any other shape (one entry given bare, a list of paths),
and so does the guard, before any code: `` `attachments` is neither a list of entries nor
the JSON text of one``, or `attachment <n> is not an object`.

The same rule holds for the connector's Drive tools that read a local file.
`update_drive_file`, `import_to_google_doc`, `import_to_google_sheets` and
`import_to_google_slides` take it as `file_path`, a full path or a `file://` URL;
`create_drive_file` takes it as `fileUrl` when that is a `file://` URL.
Each is refused before any code for a file the connector would not read: ``the file <path>
is outside the folders the connector reads: copy the file into <outbox> (make the folder if
it is missing), give that copy's full path as `file_path` and make this call again``.
`update_drive_file` then waits for a code, as an edit of a file others may read; the
imports and `create_drive_file` wait for one only when they put the file in a named folder,
which may be shared, and ask none in the principal's own My Drive (5.27.1: by where the file
lands, wherever its bytes come from; 5.26.1 held them by the source, a file on this disk). Their
`file_url` is fetched over http or https and never read from this disk, so a `file://`
URL or a path there is refused with `file_path` named. A source that cannot be parsed as a
path or a URL, or a path holding a NUL, is refused with its field named; and a staged file
the connector could not read is refused before any code, as it is for a send.

- Give the path whole, under the key `path`, the one the connector reads. It resolves
  a relative path in its own folder, expands no `~`, follows links, and then compares
  the letters as written. With no `filename` it sends a file under the name of the one
  its path leads to, so a link of another name (`plan.pdf` leading to
  `q3-board-draft.pdf`) carries a `filename` or is given by the file's own path.
- An attachment passed as content needs no staging: standard base64 `content` with a
  `filename`, or a `url` the connector fetches over http or https from a named host on the
  internet (from a host only this machine or its network answers it fetches nothing). Its
  own download link for a Drive file or a mail attachment (`/attachments/<id>`) is not
  one: it reads that from a file it saved on this disk, so the guard refuses the link and
  asks for the file's path, staged in the outbox.
- The approval covers the file's bytes, not only its path. The guard hashes each file
  the connector will read when it asks for the code and again when the call is made, so
  a copy replaced in between needs a new approval. The request ends `The approval covers
  each file the call has the connector read as it is now, so name those files to the
  principal too: one changed before the call needs a new code.` Show the principal each
  file's name with the text. A file that cannot be read when the call is made refuses
  it (`<path> cannot be read (<why>)`), and so does one the guard cannot hash in 2
  seconds, since a harness passes over a hook that runs past its time. Leave the staged
  copy as it is until the call has returned: the connector reads it a moment after the
  guard does.
- Every session shares the one outbox, so give the copy a name no other session would
  pick; a subfolder of your own inside the outbox is still inside it.
- A sandboxed Codex session may write the outbox once setup has granted it, as it has
  the board. `synthesis doctor` fails its `codex board access` line when either folder
  is left out, and running the onboarding setup for Codex again grants it.
- `synthesis doctor` has an `outbox` line: the folder is there to write, and a running
  connector was started with it. A connector started before its `start.sh` named the
  outbox keeps refusing a staged file until it is restarted. One kept running by its
  auto-start reads the outbox of the synthesis home its unit carries: `doctor.sh` beside
  `start.sh` says which, and `uninstall-autostart.sh` followed by `install-autostart.sh`,
  run from the session's shell, replaces a unit that carries another.

## Related

- [`synthesis-message-guard`](../../synthesis-message-guard/SKILL.md) — the mechanical enforcement layer: a fail-closed pre-send hook that blocks a send until the text passes the register and format scan and the principal approves that exact call. This skill states the conventions; message-guard makes the scan and the approval impossible to skip, and the gates above remain the composing agent's to run.
- [`synthesis-content-quality`](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.1/skills/synthesis-content-quality/SKILL.md) and [`synthesis-writing-pitfalls`](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.1/skills/synthesis-writing-pitfalls/SKILL.md) — the detection catalogs behind the compose-time voice gate.
- [`synthesis-writing-craft`](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.1/skills/synthesis-writing-craft/SKILL.md) — the positive craft principles underneath any drafted correspondence.
- [`synthesis-disclosure-policy`](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.1/skills/synthesis-disclosure-policy/SKILL.md) — a sibling config-driven pattern (a published-precedent ledger instead of a persona registry) for the adjacent question of what may be said about real parties, rather than who's speaking.

A private companion configuration — the user's actual persona registry, exact signature wording, and any organization-specific rules layered on top (assignment routing, approval-phase state, team-specific content limits) — belongs in their private skill collection. This public skill carries the mechanism only.
