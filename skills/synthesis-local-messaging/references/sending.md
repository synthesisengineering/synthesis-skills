# Sending one approved message

Read before any send, and after any outcome other than `dispatched`. The send is
`scripts/messages_send.py`: the v5 send guard (requirement R3.1) around one call
to the fixed Messages script `scripts/messages_transport.js`. It replaced the
0.1.0 coordinator, native owner and outbound readback in milestone M3; their
text is in [preserved.md](preserved.md).

## Before the command

- Draft from the conversation itself, read in Messages or with the reader, and
  follow the correspondence rules (synthesis-agent-correspondence and the
  principal's private voice rules). The principal approves the exact words and
  the exact recipient; a summary of the message is not approval.
- Write the approved text to a file in UTF-8, exactly as approved. One extra
  space is a different message and needs its own approval.
- Before displaying or filing the draft, run `synthesis sends reader-view CURRENT --reader HANDLE` separately for each recipient. Each reader gets the exact body, the visible attachment names and the earlier words visible to that person. Record what prompted the text, why that person received it, what action they would take, which events are established or conditional and whether they can use what was done for them (`usable`, in the words `reader-view` returns; [work done for the reader](../../synthesis-agent-correspondence/references/gates-and-sending.md#work-done-for-the-reader)). Run `synthesis sends checked-draft CURRENT --readings READINGS` before showing the body.
- Refresh the visible conversation before requesting approval and again before sending. If the reading uses earlier messages, record the Messages service in `channel`, the account ID in `account`, and the chat ID in `thread`. The sender checks those against the resolved conversation. The caller supplies the fresh thread text.
- A recipient is new to the context unless `thread` names the chat and they can see earlier messages in it. For a new recipient, add the sender's `introduction` to CURRENT and answer the extra questions `reader-view` returns: why now and why them, quoted from its opening before any example; what the text introduces in plain words and how it helps them, when it introduces anything; the names it defines where they first appear; and where any example begins. A reply, a request or a thank-you introduces nothing and needs only its reasons. The questions and fields are in synthesis-agent-correspondence, [a reader new to the context](../../synthesis-agent-correspondence/references/gates-and-sending.md#a-reader-new-to-the-context).
- The recipient is a handle: `+<country code><number>` or an email address.

## The command and the approval

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-local-messaging/scripts/messages_send.py" --to +15551234567 --text-file reply.txt --current-draft current.json --readings readings.json [--account ACCOUNT_ID]
```

To check a draft without sending it, include `--check-draft` on the command above. Use the
intended account and conversation. The check reads the route in Messages, compares the
reviewed words and checks any required calendar evidence for this call. It never asks
for or spends send permission. A subsequent send repeats these checks with its own
call and follows the ordinary approval process.

The sender names no session. When the guard lets a command that runs `messages_send.py` by name through, it files a
one-use ticket for the session its hook names, and only on the granting session's ticket, taken within a minute, can
a send spend an entry of a reviewed batch (synthesis-message-guard, references/config.md, "Batches"). A run the guard
did not see as the sender's (a link, `runpy`) finds no ticket, and its send waits for its own code as before.

A Claude Code or Codex session can switch transcripts after the guard issues its ticket. The guard checks
the replacement for approval once it verifies that the same client registered it for that session.
If the guard cannot tell which session started the sender, the send waits for its own code.

1. It refuses at once when an earlier attempt with this recipient and text
   exists, unless that attempt is known not to have reached the send call.
2. It checks the readings against the exact text, handles, visible attachment names and supplied history. Then it finds the one existing one-to-one iMessage chat with the handle through
   `scripts/messages_route.js`, which only reads accounts and chats. No chat, or
   only an SMS account or a group, refuses: start the conversation in Messages
   first. Two matching accounts refuse until `--account` names one.
3. The send guard checks the principal's forbidden phrases from
   `~/.synthesis/v5/config.json`, then looks for their approval of this exact
   recipient and text. Without one, it prints `needs-approval` with a reason
   that names a six-character code. Show the principal the recipient and the
   text, and ask them to reply `approve <code>`. Only their own prompt grants
   it. The request waits a day, or 15 minutes when the text names a clock time;
   the approval lets exactly one send through, begun within 15 minutes of their
   reply. Then run the identical command again.
4. It records the attempt as uncertain, then makes exactly one send call (two with a photo). The
   text travels to `messages_transport.js` through a private, already-unlinked
   file descriptor, never through argv or script source. The script checks the
   account, chat and participant again and expiry once more right before its
   first `send`.

An unreadable config, or a runtime that cannot be found, refuses: the send guard
fails closed.

## A group or an SMS chat, by its members (2026-10-20)

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-local-messaging/scripts/messages_send.py" --members +15551234567,+15557654321 --text-file post.txt --current-draft current.json --readings readings.json [--service iMessage|SMS] [--account ACCOUNT_ID]
```

`--members` names an existing chat by exactly its members: the one iMessage or
SMS chat, group or one-to-one, whose people are those handles and nobody else.
It was built for a trip's SMS group the principal set up with two friends, so an
agent could post logistics there under the same approval as any other send.

- The route script reads every connected iMessage and SMS account and keeps
  only chats whose member handles equal the set given, in any order. None
  refuses; two (say an iMessage group and an SMS group with the same people)
  refuse until `--service` or `--account` picks one. It never creates a chat,
  never moves a chat to another service, and never uses RCS.
- The approval binds every member, the chat's service, the text and the chat
  itself, and the code request names all of them: show the principal the
  members, the service and the exact text. Approving one set of members covers
  no other set.
- Right before its single send call, the transport script checks the account
  and its service again and requires the chat's members to equal the approved
  ones, each by identity and handle. Anyone added or removed since then stops
  the send as `not-sent` with `participants changed`, and a new approval is
  needed.
- Outcomes, the record and the never-resend rule are the same as above.

For monitoring the same group, see `watched_chats` in
[adapter-contract.md](adapter-contract.md): the reader then keeps every message
in that chat as a note, not only the ones that name the principal.

## A photo, alone or with a caption (2026-10-22)

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-local-messaging/scripts/messages_send.py" --to +15551234567 --photo dinner.jpg --text-file caption.txt --current-draft current.json --readings readings.json
```

The principal's ruling on 2026-10-22: iMessage and SMS photos send directly, under the same approval. `--photo`
works with `--to` or `--members`, and `--text-file` may be left out for a photo alone.

- One photo per send: `.jpg`, `.jpeg`, `.png`, `.heic`, `.heif`, `.gif` or `.webp`, at most 100 MB.
- The approval names the photo by its name, size and SHA-256 along with the text and recipient, so a
  different photo, or the same one edited, needs its own approval. Show the principal the photo itself (open
  it) as well as the text before asking for the code.
- The packet carries the photo's path, size and change time, never its bytes. Just before sending, the
  transport checks that size and change time again; a photo edited since it was read stops the send as
  `not-sent` with `attachment changed`, and the principal approves the new one.
- The photo goes first and the text after it, as its caption: two send calls in one attempt. When the photo's
  call returns and the text's fails, the outcome is `uncertain`, never resent: the principal checks Messages and
  sends the caption by hand if it is missing.
- A text-only send keeps the record key it had before photos, so its earlier attempts still refuse a repeat.

## WhatsApp: a prefill the principal sends (2026-10-22)

WhatsApp's Mac app has no scripting interface, and the principal ruled that an agent prepares the message and
they press Send. `scripts/whatsapp_prefill.py` does exactly that much:

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-local-messaging/scripts/whatsapp_prefill.py" --to +15551234567 --text-file reply.txt [--photo dinner.jpg]
```

- It opens `whatsapp://send` with the number and the exact text, once. Nothing is sent, so no approval code is
  asked for: the principal reads the text in WhatsApp and presses Send. With `--photo` it also shows the photo
  in Finder to drag into the chat.
- It refuses a number with no one-to-one chat in WhatsApp's database (it never starts a chat), found by the
  number's own id or by the linked id WhatsApp may keep instead, and reads chat sessions and linked ids only,
  never messages. A link cannot name a group, so groups are never prefilled. Text is at most 4,096 characters.
- Stop at the prefill. A Send pressed by computer use afterwards is a send, and the send guard holds it for a
  code (5.1.5); the ruling is that the principal presses it.

## Outcomes

| status | exit | means | next |
|---|---|---|---|
| `draft-checked` | 0 | The draft check succeeded. Nothing was authorized or sent. | Keep the exact draft for review. |
| `dispatched` | 0 | Every send call returned; `parts` names them (`photo`, `text`). Delivery and acknowledgement stay unknown. | Note it in the plan with the time. A repeat of the same text to the same person is refused. |
| `not-sent` | 3 | The fixed script stopped before its send call (for example the account went offline). | Fix the cause; the spent approval does not carry over, so the principal approves again. |
| `uncertain` | 3 | Anything else: a timeout, a lost process, an error after the call. It may have sent. | Never resend. Tell the principal; they check the conversation in Messages and send by hand if needed. |
| `refused` | 2 | Nothing was sent: no chat, a malformed request, a forbidden phrase, an earlier attempt. | Read the reason. |
| `needs-approval` | 2 | Nothing was sent. | Show the exact recipient and text; wait for `approve <code>`. |

A matching outbound row in the Messages database never upgrades `uncertain`:
the scripting interface returns no message identifier, and the principal may
have sent the same words by hand. The attempt record keeps the recipient, a hash
of the text and the outcome under the sealed `~/.synthesis/v5/approvals/imessage-sends/`, never
the text, and is dropped after 30 days.

## What the send never does

No WhatsApp sending (only the prefill above, which sends nothing), fallback between iMessage and SMS, RCS,
chat creation, a group reached by anything but exactly its members, recipient alias lookup, retry,
account discovery beyond the chats with the handles given, permission change, or
injected bridge. Required Apple Events permission and database access come
from ordinary platform controls. The synthetic tests run both fixed scripts
under a Node double of the scripting bridge; they do not exercise the real
Messages app, its permissions, a real account, delivery or read receipts.
