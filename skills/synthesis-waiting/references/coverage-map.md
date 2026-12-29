# Coverage map: synthesis-waiting

Where text that left SKILL.md lives now.

## The full description

The description in SKILL.md's frontmatter was shortened to fit Claude Code's skill listing (BACKLOG C6, 2026-11-20); this is the full description it replaced, word for word.

```yaml
description: "Arm a watcher before a turn ends on an expected event: a peer's message, a CI run, a file, a clock time. Covers synthesis wait, the inbox peek, what wakes each harness and what a watcher costs. Use when a reply would say 'waiting for', 'when it lands' or 'I'll pick it up once'."
```

## What the forms print (1.4.0, 2026-12-26)

The bullets under "The commands" in SKILL.md moved word for word to [commands.md](commands.md), to make room for binding rule 10 and the `wait checks` line. There they gain one bullet on `wait checks`, its exit code 1 and its two causes of exit 2.

## Waking an idle Claude Code chat (1.5.0, 2026-12-27)

The table in [watchers.md](watchers.md) said of Claude Code, word for word: "The app's own session-to-session message.
`synthesis msg --wake` has no command for it and says so." Since 5.83.0 it has one where chats are messaged across Macs, so
the row says both.

In 1.5.1 (2026-12-28) that row says that a watcher stands beside a chat when its app opens it, and at each turn's end. The
words it replaced: "synthesis leaves one behind at each turn's end".
