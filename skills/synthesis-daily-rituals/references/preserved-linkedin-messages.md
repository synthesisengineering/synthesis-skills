# Preserved: the LinkedIn message read, retired in 3.33.0

Read only to review the retirement. From 3.8.0 to 3.32.0 the rituals read LinkedIn's conversation list in a browser
signed in as the principal. **Reason for retiring it:** LinkedIn does not allow third-party software or browser
extensions that scrape, modify the appearance of, or automate activity on its website, and says that members who use
such tools risk having their accounts restricted or shut down
([Automated activity on LinkedIn](https://www.linkedin.com/help/linkedin/answer/90586),
[Prohibited software and extensions](https://www.linkedin.com/help/linkedin/answer/a1341387)). A ritual that reads
the list for the principal puts the principal's account at that risk on every run. So the rituals no longer read
LinkedIn in any browser, and binding rule 13 says so. The reader (`scripts/linkedin_messages.py`) and its tests left
with the read; git history keeps them. Messenger's read is unchanged.

Each passage below is the retired text, unchanged, inside a `~~~~` fence, so its links stay as they were written.

Contents: Retired from SKILL.md · Retired from day-start.md · Retired from day-end.md · Retired from
mid-day-and-modes.md · Retired from scripts.md · Retired from sync-watermarks.md · Lines reworded, as they stood ·
The reference file, whole.

## Retired from SKILL.md

Binding rule 13, whose number now carries the rule that the rituals never read LinkedIn, and its line in the contents:

~~~~text
13. **LinkedIn's conversation list is read from the new-message view, never the bare messaging page,** which opens the newest conversation and marks it read. Scroll back to the day the plan names and stop there. Open a thread only when its preview cannot show whether something is owed, and name each one opened.
- [references/linkedin-messages.md](references/linkedin-messages.md): LinkedIn messages as a declared surface: the declaration, the read from the new-message view, the coverage line, what is owed. Read before a sync in a workspace that declares it.
~~~~

## Retired from day-start.md

Step 3b, the channel sync:

~~~~text
- [ ] **LinkedIn messages** — when the workspace declares `.agents/linkedin-sync.yaml`: `python3 -s <rituals>/scripts/linkedin_messages.py plan --config .agents/linkedin-sync.yaml`, for each inbox open the address it prints (the new-message view, never the bare messaging page), scroll the list back to the day it names and stop there, save the conversation list's text, then `linkedin_messages.py parse` and `sync_watermark.py advance --surface linkedin ... --coverage <its output>`. No thread is opened unless a preview cannot show whether something is owed, and each one opened is named. The coverage line goes in the plan ([linkedin-messages.md](linkedin-messages.md)).
~~~~

## Retired from day-end.md

The final capture:

~~~~text
- [ ] **LinkedIn messages final capture** — when the workspace declares `.agents/linkedin-sync.yaml`: the same read as Day-Start Step 3b, from the new-message view and never the bare messaging page ([linkedin-messages.md](linkedin-messages.md)). Its coverage line goes in the day-end record word for word, and its `linkedin` targets are part of the gate below.
~~~~

## Retired from mid-day-and-modes.md

Item 6 of the surfaces a sync request covers; the items after it moved up one:

~~~~text
6. **LinkedIn messages** — when `.agents/linkedin-sync.yaml` exists: each declared inbox's conversation list, read from the new-message view back to the day the last read reached, with its coverage line ([linkedin-messages.md](linkedin-messages.md)).
~~~~

## Retired from scripts.md

Two rows of the command table:

~~~~text
| `python3 -s <rituals>/scripts/linkedin_messages.py plan --config .agents/linkedin-sync.yaml` | per declared inbox (`focused`, `other`; both when none is declared), `open  <that inbox's address in the new-message view>` and `read  <inbox>: read through <day> <HH:MM>; scroll back past that moment, stop there, and pass --inbox <inbox> --since <that moment>`, or `never read; scroll back to <the day two weeks back>, ...` (`--today YYYY-MM-DD` sets the day it counts from) | 2 on a declaration it cannot use (no workspace, inboxes not a list, an inbox it has no address for) |
| `python3 -s <rituals>/scripts/linkedin_messages.py parse --text <saved list text> --read-at <ISO time> [--inbox NAME] [--since DAY-OR-MOMENT] [--opened N] [--empty] [--json]` | `LinkedIn messages, <inbox>: N conversations read from the list, back to <day>; K end with someone else (U unread, LinkedIn asks for a reply on G); none opened`, then a line naming any conversation the list marks as open (it is counted as opened), then one line per conversation that ends with someone else | 1 when the read stopped short of `--since` or an entry could not be read; 2 when the text holds no conversation list (and `--empty` was not passed) or shows a sign-in page or security check, or when `--empty` was passed over a text that holds conversations |
~~~~

## Retired from sync-watermarks.md

The reader's entry in the list of what moves a watermark:

~~~~text
- `scripts/linkedin_messages.py` reads LinkedIn's conversation list, whose
  `linkedin` watermark (one target per inbox) moves only with that reader's
  coverage: a list that loads as it scrolls is read only as far back as it was
  scrolled, the same rule as a local message store
  ([linkedin-messages.md](linkedin-messages.md)).
~~~~

## Lines reworded, as they stood

day-sweep.md, step 1 and step 2:

~~~~text
   The plan lists each due mailbox and each LinkedIn or Messenger inbox named by
   declares (LinkedIn, Messenger, local messages through `synthesis-local-messaging`), meeting notes and transcripts
~~~~

sync-watermarks.md, `window`:

~~~~text
  Chat space, a LinkedIn or Messenger inbox, or a local messaging app, read back
~~~~

sync-watermarks.md, the Messenger reader's entry, which now states the rule the LinkedIn entry stated before it:

~~~~text
- `scripts/messenger_messages.py` reads Messenger's chat list the same way: its
  `messenger` watermark (one target per inbox: `chats`, `requests`, `archived`)
  moves only with that reader's coverage, and the coverage dates each row the
  latest its age allows ([messenger-messages.md](messenger-messages.md)). Each list reader's coverage names its inbox, so
~~~~

messenger-messages.md, step 5:

~~~~text
   coverage, as LinkedIn's does.
~~~~

version-history.md keeps the words of its v3.8.0 entry; the entry's link to the reference file now points here.

## The reference file, whole

`references/linkedin-messages.md` as it stood in 3.32.0:

~~~~markdown
# LinkedIn messages as a declared surface

Read before a sync in a workspace that declares `.agents/linkedin-sync.yaml`. `<rituals>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals`;
`<W>` is the workspace.

## Why it is a surface of its own

LinkedIn reaches a mailbox only as notification emails, which often hide the text and never cover InMail or the
messages LinkedIn chooses not to email about. A principal found messages there that no ritual had shown him. The
conversation list itself shows what a ritual needs without opening anything: who, the day, who spoke last, the whole
last message, unread counts and LinkedIn's own "Reply?" nudge.

## The declaration

```yaml
# .agents/linkedin-sync.yaml
workspace: personal
inboxes: [focused, other]            # the inboxes to read; both when left out
```

## The address

**Never load `https://www.linkedin.com/messaging/` itself:** it opens the newest conversation by itself, and when
that one is unread the read marks it read. The read opens the new-message view,
`https://www.linkedin.com/messaging/thread/new/`: the same list on the left, an empty composer on the right, and
no conversation opened. Nothing is typed into the composer. A conversation's own address shows the list too, but
a conversation set aside for the read to open can gain a new message, which the read would then mark read.

There are two inboxes. **Focused** is the one the page opens with. **Other** is where LinkedIn files messages from
people the account is not connected to (message requests, recruiters, some InMail); on the page it sits behind
the menu on the "Focused" button, and nothing announces what arrives there. It has an address of its own,
`https://www.linkedin.com/messaging/thread/new/?inboxType=SECONDARY`, so reading it needs no click. The first
live read of it found conversations no ritual had shown.

Once the page has loaded, check two things before reading: the address still starts
`https://www.linkedin.com/messaging/thread/new/`, and no entry in the list is marked as the active conversation. If LinkedIn sent the page to a conversation, that
conversation was opened: `parse` counts and names it, and the plan says so.

## The read

1. `python3 -s <rituals>/scripts/linkedin_messages.py plan --config .agents/linkedin-sync.yaml` prints, per inbox,
   the address to open and how far back to scroll: past the moment the last read reached, or to two weeks back for
   a first read.

   ```text
   open  https://www.linkedin.com/messaging/thread/new/  (focused, in the new-message view: the list beside an empty composer; never the bare messaging page)
   read  focused: read through 2026-11-10 09:45; scroll back past that moment, stop there, and pass --inbox focused --since 2026-11-10T09:45:00-05:00
   open  https://www.linkedin.com/messaging/thread/new/?inboxType=SECONDARY  (other, in the new-message view: ...)
   read  other: never read; scroll back to 2026-10-28, stop there, and pass --inbox other --since 2026-10-28
   ```

   Steps 2 to 5 are done once for each inbox, with its own address, its own day and its own watermark target.

2. Open that address in the browser profile where the principal is signed in to LinkedIn. Scroll the conversation
   list (the left pane, not the page) one screen at a time, and look at the oldest entry's day after each step.
   **Stop as soon as an entry dated before the day `plan` named shows.** The list loads older conversations for as long as
   it is scrolled, so a script that scrolls "to the bottom" never arrives: on the first live read one loaded more
   than 500 conversations in about a minute before it was stopped. Click no conversation.
3. Save the list's text to a file: the list element's text where the browser tool can run a page script, or the
   whole page's text where it returns that. Note the time of the read.
4. `python3 -s <rituals>/scripts/linkedin_messages.py parse --text <file> --read-at <ISO time> --inbox <inbox> --since
   <day>` prints the coverage line and the conversations that end with someone else:

   ```text
   LinkedIn messages, focused: 8 conversations read from the list, back to 2026-11-05; 5 end with someone else (3 unread, LinkedIn asks for a reply on 1); none opened
     2026-11-10 Cy Castillo: Cy: We met years ago. Would you have thirty minutes to talk about a product role?
     2026-11-09 Eli Edwards: Eli: 👍  [LinkedIn asks for a reply]
     2026-11-06 Flo Fischer: InMail • Advisory project: how it works  [InMail, 1 unread]
   ```

   A conversation the list marks as open is counted as opened and named on a line of its own, under the coverage
   line. Exit 0: the read is complete. Exit 1: it stopped short of `--since` or could not read an entry; scroll
   further or look at the entry, and read again. Exit 2: the text holds no conversation list, or shows a sign-in page or a
   security check. **At a sign-in page, a security check or any warning from LinkedIn, stop and tell the principal.**
   An inbox with nothing in it: when the page itself says the inbox holds no conversations, save the whole page's
   text and pass `--empty`, which makes a complete read of none. Without the flag that text is refused, because
   a page saved before its list loaded looks the same; with it, a text that does hold conversations is refused.
   `--json` gives every conversation (`who`, `last`, `from_me`, `speaker`, `kind`, `unread`, `nudge`, `open`,
   `preview`), the `inbox` and the coverage (`threads`, `oldest`, `since`, `opened`, `unreadable`, `complete`,
   `through`).
5. Record the read: `python3 -s <rituals>/scripts/sync_watermark.py advance --workspace <W> --surface linkedin --target
   <inbox> --through <read time> --coverage <the --json output>`. The watermark moves only with a complete read's
   coverage, as a local message store's does.
6. The coverage line goes in the plan's sync state, word for word. It names no one.

## What is owed

The candidates are the conversations that end with someone else. From each preview:

- A thank-you or a reaction to the principal's own message is closed. Say so in one line; it needs nothing.
- Anything that asks, offers or invites goes to the plan with its day and the whole last message.
- An unread count, an InMail and LinkedIn's "Reply?" nudge are reasons to look, not verdicts.
- Open a thread only when the preview cannot show whether something is owed. Opening marks it read, so name each
  opened conversation in the plan and pass their number as `--opened`.

A reply is a send like any other: it goes through the correspondence skill, in the lane and with the signature rule
the principal has set for that site, and the send guard holds it for the principal's code (LinkedIn messaging is on
its list of messaging sites). The ritual itself sends nothing.

## What the list does not give

- **The minute.** Today's entries carry a clock time; older ones carry only the day, which stands for its last moment:
  a read reaches the last read's moment only with an entry dated before that day, so reads overlap by up to a day.
  A read with no `--since` moves no watermark.
- **A thread id.** List entries carry no link. A conversation is known by its participants' names, and the
  watermark is per inbox, not per conversation.
- **Everything at once.** The list is virtual: only what has been scrolled into view is in the text.
- **A filtered view.** The buttons above the list (Jobs, Unread, Connections, InMail, Starred) narrow an inbox;
  they are not inboxes, and the read presses none of them. InMail arrives in the focused or the other list.
- **Archived and Spam.** Both sit in the same menu as the other inbox; neither is read.
- **Page inboxes.** A page the account administers has an inbox of its own, listed beside the conversation list.
  None is read.
~~~~
