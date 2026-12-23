# Answering on LinkedIn and Messenger

Read before answering a message on LinkedIn or Facebook Messenger: one the daily read listed (`synthesis-daily-rituals`,
its reference on each site), or one the principal asks you to answer. The daily read only lists messages and sends
nothing; a reply is written and sent by the steps here.

## Before the first reply

- **Use the browser where the principal is signed in,** on a tab of your own, and leave their other tabs alone.
- **The account is theirs, and so is the choice.** A site may limit an account it believes software is using, and its
  terms may restrict that. Say so once, when they first set this up, then follow their decision and don't raise it
  again.
- **Stop at a check.** At a captcha, a sign-in check or a notice about unusual activity, stop and bring it to the
  principal. Never solve it, hide that software is at work, or pace the work so that it goes unnoticed.

## The steps

1. **Open the conversation.** Messenger's list links to each chat's address:
   `https://www.facebook.com/messages/e2ee/t/<id>/` for an encrypted chat, `https://www.facebook.com/messages/t/<id>/`
   for a plain one. LinkedIn's list carries no link: click the person's row, then read the address,
   `https://www.linkedin.com/messaging/thread/<id>/`. Opening a conversation marks it read, so name it in the plan.
2. **Read the thread itself,** back to where its topic starts; the list shows only the last message. Then run the
   [reply-history gate](gates-and-sending.md#1-reply-history-gate--before-composing) over the principal's other
   channels.
3. **Write it** in the lane and voice the principal has set for that site ([lanes-and-voice.md](lanes-and-voice.md)),
   short enough for a chat, and give it the [recipient read](gates-and-sending.md#recipient-read).
4. **Ask once,** with the exact words and the person's name. One reply is one browser call that the send guard holds
   for the principal's code. Several go in a batch, on one code.
5. **Read the live thread again right before sending**
   ([the third gate](gates-and-sending.md#3-pre-send-relevance--grounding-gate--at-send-time)). If anyone has written
   since, stop and show the principal what changed.
6. **Send, then read it back:** the words stand once in the conversation, as the principal's, and the box is empty.
   Record the send in the plan with the day and the person.

## One reply

One `browser_batch` on the tab that shows the conversation: click in the message box, type the words (shift+Return for
a line break), and send. On LinkedIn the last action is a click on **Send**; on Messenger it is Return. Give each click
and key a summary that says what it does. Prepare the call with `synthesis approvals prepare`, and once the principal
has approved it, make the same call unchanged.

A harness without `browser_batch` does the same in one call of the browser tool it has. In Codex that is one program of
its computer-use tool, with the words written out in it and a title that says it sends them, and to whom.

## Several replies on one code

This needs Claude Code's browser tools, whose `browser_batch` sends each entry; in another harness `synthesis sends batch`
refuses an entry for either site, so make each reply alone. A batch file (`synthesis-message-guard`,
references/config.md, "Batches") takes 1 to 50 entries. One for either site names the conversation and the words, and
nothing else:

```json
{"batch": "replies-2026-12-23", "project": "inbox-backlog", "entries": [
  {"channel": "linkedin", "to": "linkedin.com/messaging/thread/2-abc123==", "text": "Thanks, Tuesday works."},
  {"channel": "messenger", "to": "facebook.com/messages/e2ee/t/1000000001", "text": "Thanks, Tuesday works."}]}
```

Once the principal has opened the batch, each entry goes as one `browser_batch`, on a fresh tab you made with
`tabs_create` and have already navigated to that conversation:

1. **A navigate** to the conversation's address on that tab, which loads the page again.
2. **On LinkedIn, the script `synthesis sends composer-focus` prints.** The page loads with the cursor outside the
   message box; the script waits for the box and puts the cursor in it.
3. **The words,** typed with shift+Return for each line break; first select-all and Delete, if an old draft may be in
   the box.
4. **Last, the script `synthesis sends script --entry <digest prefix>:<its number>` prints,** unchanged.

That script sends only when the page is the entry's conversation, the box holds exactly the entry's words, and nothing
is attached or marked as a reply or an edit. Its report says `"sent": true`, or shows which check failed (below). The
entry is used either way, so a reply that did not go needs a new approval.

## When the report says it did not send

| The report shows | Usual cause | What to do before asking again |
|---|---|---|
| `"box": "ambiguous"` | another conversation is open in a pop-up | close the pop-ups, so the page has one message box |
| `"box": "none"` | the page had not loaded, or the conversation takes no reply | read the page |
| `"conversation": false` | the tab ended on another page | open the conversation on a fresh tab |
| `"words": false` | an old draft was in the box, or some typing was lost | clear the box before typing |
| `"staged"` above 0 | a file, a picture or a link's preview card is attached | remove it: a batch carries words only |
| `"marks"` above 0 | the box is answering or editing one message | close that first |
| `"controls": 0` | the box shows no Send button | on LinkedIn, set the message box to send by the button, not by Enter |

A first message to someone new has no conversation address yet, so it goes on a code of its own, never in a batch.
